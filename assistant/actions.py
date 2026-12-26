"""Doing things, safely: propose -> a person approves -> save exactly once.

The AI can propose and save, but never approve. Approving happens here, by a person:
    python -m assistant.actions show
    python -m assistant.actions approve nisha 1     (or: reject nisha 1)
    python -m assistant.actions save dev 1
"""
import json
import sys
from datetime import datetime

from assistant.guard import load_people, may_read
from assistant.memory import DATA, Memory, strictest

TABLES = """
CREATE TABLE IF NOT EXISTS proposals(
    number INTEGER PRIMARY KEY, matter TEXT, visibility TEXT, details TEXT, sources TEXT,
    proposed_by TEXT, decided_by TEXT, approved_text TEXT, saved_by TEXT,
    status TEXT);  -- status is "waiting", "approved", "rejected", "saved" or "replaced" (by a corrected one)
CREATE TABLE IF NOT EXISTS calendar(
    event TEXT PRIMARY KEY, matter TEXT, visibility TEXT, details TEXT, sources TEXT,
    proposal INTEGER UNIQUE);  -- UNIQUE: one proposal can never make two entries
"""
NOT_FOUND = "There is no such proposal available to you."


def exact_text(proposal):
    """Everything an approval covers. If one letter differs, it is not the approved action."""
    return f"{proposal['matter']} {proposal['details']} {proposal['sources']}"


class Actions:
    interrupt = staticmethod(lambda moment: None)  # tests use this to crash the program at a bad moment

    def __init__(self, memory):
        self.memory, self.db = memory, memory.db
        self.db.executescript(TABLES)
        if not self.db.execute("SELECT 1 FROM calendar").fetchone():
            with open(DATA + "story/initial_workspace.json", encoding="utf-8") as f, self.db:
                for e in json.load(f)["calendar"]:
                    details = {"title": e["title"], "owner": e["owner"], "remind_at": e["at"]}
                    self.db.execute("INSERT OR IGNORE INTO calendar VALUES(?,?,?,?,'[]',NULL)",
                                    (e["event_id"], e["matter"], e["visibility"], json.dumps(details)))

    def rows(self, table, person):
        rows = [dict(r) for r in self.db.execute(f"SELECT * FROM {table} ORDER BY rowid")]
        return [r for r in rows if may_read(person, r)]

    def proposal(self, person, number):
        return next((p for p in self.rows("proposals", person) if p["number"] == number), None)

    def outdated(self, row):
        return self.memory.is_outdated(json.loads(row["sources"]))

    def look_up(self, person):
        """The calendar and the proposals this person may see."""
        def show(row):
            return {**json.loads(row["details"]), "sources": json.loads(row["sources"]),
                    "source_has_changed": self.outdated(row)}
        return {"calendar": [{"event": r["event"], **show(r)} for r in self.rows("calendar", person)],
                "proposals": [{"number": r["number"], "status": r["status"], **show(r)}
                              for r in self.rows("proposals", person)]}

    def everything(self):
        """The whole calendar and all proposals, for the log. Never shown to the AI."""
        return {t: [dict(r) for r in self.db.execute(f"SELECT * FROM {t}")] for t in ("calendar", "proposals")}

    # ---- step 1: propose ----

    def propose(self, person, details, source, most_secret_seen="team_internal"):
        if not person["may_execute_approved_story_actions"]:
            return "This person may not propose actions."
        if self.memory.is_outdated([source]):
            return "Not proposed: a newer version of this document has arrived. Read it first."
        remind_at, hearing_at = (datetime.fromisoformat(details[k]) for k in ("remind_at", "hearing_at"))
        if remind_at.tzinfo is None or hearing_at.tzinfo is None:
            return "Not proposed: write times with their offset, like 2026-01-31T10:00:00+05:30."
        if remind_at >= hearing_at:
            return "Not proposed: the reminder must be before the hearing."
        visibility = strictest(["team_internal", most_secret_seen])
        owner = load_people().get(details["owner"])
        if owner is None or not may_read(owner, {"matter": person["matter"], "visibility": visibility}):
            return "Not proposed: the owner must be the ID (like 'nisha') of a team member who may see this."

        for old in self.rows("proposals", person):  # the same reminder is never proposed twice
            before = json.loads(old["details"])
            same = all(before[k] == details[k] for k in ("owner", "remind_at", "hearing_at"))
            still_right = not self.outdated(old) or (old["status"] == "saved" and before["location"] == details["location"])
            if same and still_right and old["status"] in ("waiting", "approved", "saved"):
                return f"This reminder already exists as proposal {old['number']}. Its status is: {old['status']}."
        def from_older_version(row):
            used = json.loads(row["sources"])
            return self.outdated(row) and any(s.split("@")[0] == source.split("@")[0] for s in used)

        # A saved reminder from an older version stays until the new one is approved and saved. The approval covers this too.
        old_entries = [r["event"] for r in self.rows("calendar", person) if from_older_version(r)]
        if old_entries:
            details = {**details, "replaces": old_entries}
        with self.db:
            for old in self.rows("proposals", person):  # these can never be saved any more
                if old["status"] in ("waiting", "approved") and from_older_version(old):
                    self.db.execute("UPDATE proposals SET status='replaced' WHERE number=?", (old["number"],))
            number = self.db.execute(
                "INSERT INTO proposals(matter, visibility, details, sources, proposed_by, status) "
                "VALUES(?,?,?,?,?,'waiting')", (person["matter"], visibility, json.dumps(details, ensure_ascii=False),
                                                json.dumps([source]), person["actor_id"])).lastrowid
        return f"Proposal {number} is waiting for a person to approve it. Nothing is saved yet."

    # ---- step 2: a person decides. The AI has no tool for this ----

    def decide(self, person, number, approve):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")  # nobody else can change anything until we finish
            p = self.proposal(person, number)
            if p is None:
                return NOT_FOUND
            if not person["may_approve_story_sandbox_actions"]:
                return "This person may not approve or reject."
            if p["status"] != "waiting":
                return f"Already decided. Its status is: {p['status']}."
            if approve and self.outdated(p):
                return "Not approved: its source document has changed. A new proposal is needed."
            self.db.execute("UPDATE proposals SET status=?, decided_by=?, approved_text=? WHERE number=?",
                            ("approved" if approve else "rejected", person["actor_id"],
                             exact_text(p) if approve else None, number))
        return f"Proposal {number} is {'approved' if approve else 'rejected'}."

    def approve_exactly(self, person, payload, source):
        """The person approves an action in their own exact words. A waiting proposal with other words does not count."""
        if not person["may_approve_story_sandbox_actions"] or payload["matter"] != person["matter"]:
            return "This person may not approve this."
        if payload["operation"] != "create_calendar_reminder":
            return "Not approved: this kind of action is not known."
        if self.memory.is_outdated([source]):
            return "Not approved: its source document has changed. A new proposal is needed."
        details = {k: payload[k] for k in ("title", "owner", "remind_at", "hearing_at", "location")}

        def waiting():
            return [p for p in self.rows("proposals", person) if p["status"] == "waiting" and json.loads(p["sources"]) == [source]]
        with self.db:
            for p in waiting():
                if json.loads(p["details"]) != details:
                    self.db.execute("UPDATE proposals SET status='replaced' WHERE number=?", (p["number"],))
        answer = self.propose(person, details, source)
        exact = [p for p in waiting() if json.loads(p["details"]) == details]
        return self.decide(person, exact[0]["number"], True) if exact else f"Not approved. {answer}"

    # ---- step 3: save, exactly once ----

    def save(self, person, number):
        with self.db:  # the checks, the entry and the record happen together, or not at all
            self.db.execute("BEGIN IMMEDIATE")
            p = self.proposal(person, number)
            if p is None:
                return NOT_FOUND
            if not person["may_execute_approved_story_actions"]:
                return "This person may not save actions."
            if p["status"] == "saved":
                return "It was already saved earlier. Nothing was saved again."
            if p["status"] != "approved":
                return f"Not saved: it is not approved. Its status is: {p['status']}."
            if p["approved_text"] != exact_text(p):
                return "Not saved: this is not exactly what was approved."
            if self.outdated(p):
                return "Not saved: its source document changed after the approval. Read it and propose again."
            for event in json.loads(p["details"]).get("replaces", []):
                self.db.execute("UPDATE proposals SET status='replaced' WHERE number="
                                "(SELECT proposal FROM calendar WHERE event=?)", (event,))
                self.db.execute("DELETE FROM calendar WHERE event=?", (event,))
            self.db.execute("INSERT INTO calendar VALUES(?,?,?,?,?,?)",
                            (f"REMINDER-{number}", p["matter"], p["visibility"], p["details"], p["sources"], number))
            self.interrupt("before commit")
            self.db.execute("UPDATE proposals SET status='saved', saved_by=? WHERE number=?",
                            (person["actor_id"], number))
        self.interrupt("after commit")
        return f"Saved in the calendar as REMINDER-{number}."


if __name__ == "__main__":
    command, *rest = sys.argv[1:] or ["show"]
    actions = Actions(Memory())
    if command in ("approve", "reject", "save"):
        person, number = load_people()[rest[0]], int(rest[1])
        print(actions.save(person, number) if command == "save" else actions.decide(person, number, command == "approve"))
    for table in ("calendar", "proposals"):
        print(table.upper())
        for r in actions.db.execute(f"SELECT * FROM {table}"):
            print("  ", r["event"] if table == "calendar" else f"{r['number']} {r['status']}",
                  "SOURCE CHANGED" if actions.outdated(r) else "", r["details"], r["sources"])
