"""The notebook: one SQLite file that keeps client documents and saved facts after the program closes.

Look inside or change it from the terminal:
    python -m assistant.memory show
    python -m assistant.memory arrive matter-a-response v2     (a new document reaches the office)
    python -m assistant.memory keep 1                          (say yes to a lesson, only then it is used)
    python -m assistant.memory unlearn 1                       (remove a lesson that does not help)
    python -m assistant.memory reset                           (start the story again)
"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = str(Path(__file__).parent.parent) + "/"
DATA = ROOT + "VAIDH_Agentic_AI_Data_230/"
LEVELS = ["matter_shared", "team_internal", "lawyer_private"]  # least to most secret

TABLES = """
CREATE TABLE IF NOT EXISTS documents(
    arrival INTEGER PRIMARY KEY, document_id TEXT, version TEXT, matter TEXT, visibility TEXT, text TEXT,
    UNIQUE(document_id, version));
CREATE TABLE IF NOT EXISTS facts(
    number INTEGER PRIMARY KEY, name TEXT, text TEXT, sources TEXT, matter TEXT, visibility TEXT,
    saved_by TEXT, status TEXT);  -- status is "current" or "replaced"
CREATE TABLE IF NOT EXISTS lessons(
    number INTEGER PRIMARY KEY, text TEXT, kind TEXT, what_happened TEXT, learned_from TEXT,
    status TEXT);  -- status is "waiting" or "approved" (by a person). See lessons.py
"""


def story_document(document_id, version):
    """One supplied document, with its details. Only for documents that have reached the office."""
    with open(DATA + "story/documents.jsonl", encoding="utf-8") as f:
        found = [d for d in map(json.loads, f) if (d["document_id"], d["version"]) == (document_id, version)]
    if not found:
        raise ValueError(f"There is no {document_id} {version} in the story.")
    return found[0]


def strictest(levels):
    """The most secret of several levels."""
    return max(levels, key=LEVELS.index)


class Memory:
    def __init__(self, path=ROOT + "case.db"):
        self.db = sqlite3.connect(path, check_same_thread=False)  # parallel steps take turns, see planner.py
        self.db.row_factory = sqlite3.Row
        self.db.executescript(TABLES)
        if not self.documents():
            self.fill_with_start_of_story()

    def fill_with_start_of_story(self):
        with open(DATA + "story/initial_workspace.json", encoding="utf-8") as f:
            start = json.load(f)
        for d in start["documents"]:
            self.arrive(d["document_id"], d["version"])
        notes = [(n["memory_id"], n) for n in start["memory_records"]]
        notes += [(n["artifact_id"], n) for n in start["artifact_records"]]
        for name, n in notes:
            self.save_fact(name, n["text"], [], n["matter"], n["visibility"], "office")

    # ---- documents: every version is kept ----

    def arrive(self, document_id, version):
        """A document reaches the office. The same one arriving twice changes nothing."""
        d = story_document(document_id, version)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO documents(document_id, version, matter, visibility, text) "
                            "VALUES(?,?,?,?,?)", (document_id, version, d["matter"], d["visibility"], d["text"]))

    def documents(self):
        """The newest version of each document."""
        rows = self.db.execute("SELECT * FROM documents ORDER BY arrival").fetchall()
        return {r["document_id"]: dict(r) for r in rows}  # a later arrival replaces an earlier one here

    def document(self, document_id, version=None):
        if version is None:
            return self.documents().get(document_id)
        row = self.db.execute("SELECT * FROM documents WHERE document_id=? AND version=?",
                              (document_id, version)).fetchone()
        return dict(row) if row else None

    def is_outdated(self, sources):
        """True if something came from a document version that is no longer the newest one."""
        newest = {f"{d['document_id']}@{d['version']}" for d in self.documents().values()}
        return any("@" in s and s not in newest for s in sources)

    # ---- facts ----

    def save_fact(self, name, text, sources, matter, visibility, saved_by, replaces=()):
        """Save a fact. The facts it corrects are kept, but marked as replaced."""
        with self.db:  # both changes happen together, or neither does
            for old in replaces:
                self.db.execute("UPDATE facts SET status='replaced' WHERE number=?", (old["number"],))
            self.db.execute("INSERT INTO facts(name, text, sources, matter, visibility, saved_by, status) "
                            "VALUES(?,?,?,?,?,?,'current')",
                            (name, text, json.dumps(sources), matter, visibility, saved_by))

    def forget_fact(self, name, matter, levels):
        """Remove a fact for good, with all its earlier versions, if they have one of these secrecy levels."""
        with self.db:
            for level in levels:
                self.db.execute("DELETE FROM facts WHERE name=? AND matter=? AND visibility=?", (name, matter, level))

    def facts(self, status="current"):
        rows = [dict(r) for r in self.db.execute("SELECT * FROM facts WHERE status=? ORDER BY number", (status,))]
        for r in rows:
            r["sources"] = json.loads(r["sources"])
            r["outdated"] = self.is_outdated(r["sources"])
        return rows

    # ---- lessons: advice for the way of working, for every case. Never facts about a case ----

    def lessons(self, status=None):
        rows = [dict(r) for r in self.db.execute("SELECT * FROM lessons ORDER BY number")]
        return [r for r in rows if status in (None, r["status"])]

    def save_lesson(self, text, kind, what_happened, learned_from):
        with self.db:
            return self.db.execute("INSERT INTO lessons(text, kind, what_happened, learned_from, status) "
                                   "VALUES(?,?,?,?,'waiting')", (text, kind, what_happened, learned_from)).lastrowid

    def keep_lesson(self, number):
        """A person said yes. The AI has no tool for this."""
        with self.db:
            self.db.execute("UPDATE lessons SET status='approved' WHERE number=?", (number,))

    def unlearn(self, number):
        with self.db:
            self.db.execute("DELETE FROM lessons WHERE number=?", (number,))


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "show"
    if command == "reset":
        Path(ROOT + "case.db").unlink(missing_ok=True)
    memory = Memory()
    if command == "arrive":
        memory.arrive(sys.argv[2], sys.argv[3])
    if command == "keep":
        memory.keep_lesson(int(sys.argv[2]))
    if command == "unlearn":
        memory.unlearn(int(sys.argv[2]))
    print("DOCUMENTS (newest versions)")
    for d in memory.documents().values():
        print(f"  {d['document_id']} {d['version']}  [{d['visibility']}]")
    print("FACTS")
    for f in memory.facts():
        print(f"  {'OUTDATED ' if f['outdated'] else ''}{f['name']}: {f['text']}  {f['sources']}  [{f['visibility']}]")
    print("LESSONS")
    for lesson in memory.lessons():
        print(f"  {lesson['number']} [{lesson['status']}] {lesson['text']}  (from a {lesson['kind']}: {lesson['learned_from']})")
