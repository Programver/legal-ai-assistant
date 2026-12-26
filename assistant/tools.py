"""The tools the AI may use. Every tool call goes through Tools.run()."""
import json
from datetime import datetime, timezone
from functools import cache

import numpy as np

from assistant.actions import Actions
from assistant.guard import may_read
from assistant.memory import DATA, LEVELS, strictest

MAX_TOOL_CALLS = 40
NOT_AVAILABLE = "This document is not available to you."  # same words if it is hidden or does not exist


# ---- loading the supplied files (each is read only once) ----

def read_lines(path):
    with open(DATA + path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


@cache
def load_judgments():
    """The same text version that the search uses, so a position given by the search points to the right place."""
    return {j["document_id"]: j for j in read_lines("rag/plain/documents.jsonl")}


ANALYSES = {  # name -> what it is good for
    "metadata": "case name and number, date, court, judges, author, parties",
    "document_type": "whether it is a judgment or an order",
    "ner": "names of people, organisations, places, dates and laws",
    "citations": "the earlier cases it mentions",
    "rhetorical_roles": "who is speaking in each passage: a side's argument, the court's reasoning, the ruling",
    "extractive_summaries": "a short summary made of the court's own sentences",
    "abstractive_summaries": "a longer summary in new words",
    "conclusions": "the result of the case",
}
ROLES = {"ISSUE": "question before the court", "FAC": "facts", "ARG_PETITIONER": "petitioner's argument",
         "ARG_RESPONDENT": "respondent's argument", "PRE_RELIED": "earlier case relied on",
         "PRE_NOT_RELIED": "earlier case not relied on", "STA": "law discussed", "RLC": "lower court's ruling",
         "ANALYSIS": "this court's reasoning", "RATIO": "legal principle", "RPC": "this court's ruling"}


@cache
def load_analysis(name):
    """One of the 8 saved analyses. Each is its own file, so a problem with one does not touch the others."""
    return {r["document_id"]: r for r in read_lines(f"annotations/{name}.jsonl")}


@cache
def load_model():
    """The model that turns a question into numbers."""
    from sentence_transformers import SentenceTransformer
    with open(DATA + "rag/encoder.json", encoding="utf-8") as f:
        settings = json.load(f)
    return SentenceTransformer(settings["model_id"], device="cpu", revision=settings["compatible_query_encoder_revision"])


@cache
def load_search(version="plain"):
    """The 3,262 text pieces and their saved numbers. There are two supplied versions: "plain" and "metadata"."""
    vectors = np.load(DATA + f"rag/{version}/embeddings.npy")
    return read_lines(f"rag/{version}/chunks.jsonl"), vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


# ---- the tools ----

class Tools:
    def __init__(self, person, memory, search="plain", shown=10, passage=1000, searches=None):
        """search: which supplied search version. shown, passage: how many judgments a search shows, and how many
        characters of each. searches: how many searches are allowed, None for no limit."""
        self.search, self.shown, self.passage, self.searches_left = search, shown, passage, searches
        self.person = person
        self.memory = memory
        self.actions = Actions(memory)
        self.log = []  # every tool call, in order
        self.opened = {}  # what the AI has opened: document ID -> how to name it as a source
        self.known_judgments = set()  # judgments behind facts in the notebook, opened on an earlier day
        self.most_secret_seen = LEVELS[0]

    def run(self, name, args):
        """Run one tool, and write down what happened."""
        tools = {"list_client_documents": self.list_client_documents,
                 "read_client_document": self.read_client_document,
                 "search_judgments": self.search_judgments,
                 "read_judgment": self.read_judgment,
                 "read_analysis": self.read_analysis,
                 "look_up_facts": self.look_up_facts,
                 "read_private_notes": self.read_private_notes,
                 "save_fact": self.save_fact,
                 "forget_fact": self.forget_fact,
                 "look_up_calendar": self.look_up_calendar,
                 "propose_reminder": self.propose_reminder,
                 "save_approved_reminder": self.save_approved_reminder}
        if len(self.log) >= MAX_TOOL_CALLS:
            return "The tool limit is used up. Answer with what you have."
        try:
            result = tools[name](**args)
        except (KeyError, TypeError, ValueError) as e:  # the AI asked for something that does not work
            result = f"Tool error: {type(e).__name__}: {e}"
        except TimeoutError:
            result = "No reply came back. It may or may not have been saved. Look at the calendar before doing anything."
        self.log.append({"time": datetime.now(timezone.utc).isoformat(), "tool": name, "args": args, "result": result})
        return result

    def list_client_documents(self):
        return [{"document_id": d["document_id"], "version": d["version"]}
                for d in self.memory.documents().values() if may_read(self.person, d)]

    def read_client_document(self, document_id, version=None):
        doc = self.memory.document(document_id, version)
        if doc is None or not may_read(self.person, doc):
            return NOT_AVAILABLE
        self.saw(doc)
        self.opened[document_id] = f"{document_id}@{doc['version']}"
        newest = self.memory.document(document_id)["version"]
        return {"document_id": document_id, "version": doc["version"], "newest_version": newest, "text": doc["text"]}

    def search_judgments(self, query):
        """Find the 10 judgments closest in meaning, with a short passage each. With 5, too many good ones were missed."""
        if self.searches_left is not None:
            if self.searches_left == 0:
                return "No more searches are allowed. Work with what you have found."
            self.searches_left -= 1
        chunks, vectors = load_search(self.search)
        scores = vectors @ load_model().encode(query, normalize_embeddings=True)
        found = {}
        for i in np.argsort(-scores):
            c = chunks[i]
            if c["document_id"] not in found:  # only the best piece of each judgment
                found[c["document_id"]] = {"document_id": c["document_id"], "score": round(float(scores[i]), 3),
                                           "title": load_judgments()[c["document_id"]]["title"],
                                           "start": c["source_start"], "text": c["text"][:self.passage]}
            if len(found) == self.shown:
                return list(found.values())

    def read_judgment(self, document_id, start=0):
        """Read 6,000 characters of a judgment, beginning at `start`."""
        j = load_judgments().get(document_id)
        if j is None:
            return "There is no judgment with this ID."
        self.opened[document_id] = document_id
        return {"document_id": document_id, "title": j["title"], "date": j["decision_date"], "start": start,
                "total_length": len(j["text"]), "text": j["text"][start:start + 6000]}

    def read_analysis(self, document_id, analysis, role=None):
        """One saved analysis of one judgment, with where it comes from. At most 6,000 characters."""
        if analysis not in ANALYSES:
            return f"There is no such analysis. Choose from: {list(ANALYSES)}"
        found = load_analysis(analysis).get(document_id)
        if found is None:
            return "There is no judgment with this ID."
        data = found["data"]
        if analysis == "rhetorical_roles":
            if role not in ROLES:
                return {"choose_a_role": {r: f"{ROLES[r]} ({n} passages)" for r in ROLES
                                          if (n := sum(p["label"] == r for p in data))}}
            data = [p["text"] for p in data if p["label"] == role]
            self.opened[document_id] = document_id  # these are the judgment's own words
        elif analysis == "citations":
            data = [{k: c.get(k) for k in ("case_name", "text", "scope")} for c in data]
        elif isinstance(data, dict):  # leave out the long lists of positions
            data = data.get("entities_map") or {k: v for k, v in data.items() if k in (
                "text", "outcome", "finality", "label") or analysis == "metadata"}
        text = json.dumps(data, ensure_ascii=False)
        return {"analysis": analysis, "document_id": document_id, "source_version": found["source_version"],
                "source_text_sha256": found["source_text_sha256"], "made_by": "a model, so it can be wrong or incomplete",
                "cut_off": len(text) > 6000, "result": text[:6000] if data else "This analysis is empty for this judgment."}

    # ---- the notebook ----

    def saw(self, record):
        """Remember the most secret thing shown to the AI. Whatever it writes later is at least that secret."""
        self.most_secret_seen = strictest([self.most_secret_seen, record["visibility"]])

    def readable_facts(self):
        return [f for f in self.memory.facts() if may_read(self.person, f)]

    def look_up_facts(self):
        """Saved facts of this person's case, given to the AI with every question. Private notes are left out."""
        return self.show([f for f in self.readable_facts() if f["visibility"] != "lawyer_private"])

    def read_private_notes(self):
        notes = self.show([f for f in self.readable_facts() if f["visibility"] == "lawyer_private"])
        return notes or "No private notes are available to this person."

    def show(self, shown):
        for f in shown:
            self.saw(f)
            self.known_judgments |= {s for s in f["sources"] if "@" not in s}
        return [{"name": f["name"], "fact": f["text"], "sources": f["sources"],
                 "status": "OUTDATED: a newer version of its source has arrived" if f["outdated"] else "ok"}
                for f in shown]

    def save_fact(self, name, text, source):
        """One fact has one source, so when a document changes, only the facts taken from it are affected."""
        if "team_internal" not in self.person["allowed_visibility"]:
            return "This person may read the notebook but not change it."
        source = source.split("@")[0]  # "matter-a-petition@v1" is accepted too
        if source == "conversation":  # not a proven fact, so the notebook always shows who said it
            origin = f"said by {self.person['actor_id']}"
        elif source in self.opened:
            origin = self.opened[source]
        else:
            return "Not saved. Open the source first, then name it by its document ID."
        # Correcting a fact never makes it less secret than it was.
        old = [f for f in self.readable_facts() if f["name"] == name]
        level = strictest([self.most_secret_seen] + [f["visibility"] for f in old])
        self.memory.save_fact(name, text, [origin], self.person["matter"], level,
                              self.person["actor_id"], replaces=old)
        return f"Saved as {level}."

    def forget_fact(self, name):
        if "team_internal" not in self.person["allowed_visibility"]:
            return "This person may read the notebook but not change it."
        if name not in [f["name"] for f in self.readable_facts()]:
            return "There is no fact with this name."
        self.memory.forget_fact(name, self.person["matter"], self.person["allowed_visibility"])
        return "Forgotten."

    # ---- reminders (the rules are in actions.py) ----

    def look_up_calendar(self):
        found = self.actions.look_up(self.person)
        for row in self.actions.rows("calendar", self.person) + self.actions.rows("proposals", self.person):
            self.saw(row)
        return found

    def propose_reminder(self, title, owner, remind_at, hearing_at, location, source):
        source = source.split("@")[0]
        if "@" not in self.opened.get(source, ""):
            return "Not proposed. Open the client document that confirms the hearing first, then name it as source."
        details = {"title": title, "owner": owner, "remind_at": remind_at, "hearing_at": hearing_at, "location": location}
        return self.actions.propose(self.person, details, self.opened[source], self.most_secret_seen)

    def save_approved_reminder(self, number):
        return self.actions.save(self.person, number)


# ---- how the tools are described to the AI ----

def describe(tool, description, /, **inputs):
    return {"type": "function", "name": tool, "description": description, "strict": True,
            "parameters": {"type": "object", "properties": inputs, "required": list(inputs),
                           "additionalProperties": False}}


TOOL_LIST = [
    describe("list_client_documents", "List the client documents this person may read."),
    describe("read_client_document", "Read one client document. version null gives the newest one.",
             document_id={"type": "string"}, version={"type": ["string", "null"]}),
    describe("search_judgments", "Search 230 public court judgments by meaning. Returns the 10 closest judgments, each with "
             "the start of its closest passage; start says where it sits. Some may not fit. Legal words work better than everyday words.",
             query={"type": "string"}),
    describe("read_judgment", "Read part of a court judgment (6,000 characters from start). To read around a search result, "
             "begin a little before its start.",
             document_id={"type": "string"}, start={"type": "integer"}),
    describe("read_analysis", "Read a saved analysis of one judgment. Much shorter than the judgment. "
             + "; ".join(f"{a}: {d}" for a, d in ANALYSES.items())
             + ". role is only for rhetorical_roles, and null otherwise: " + ", ".join(f"{r} ({d})" for r, d in ROLES.items()),
             document_id={"type": "string"}, analysis={"type": "string", "enum": list(ANALYSES)},
             role={"type": ["string", "null"], "enum": [*ROLES, None]}),
    describe("read_private_notes", "Read the private lawyer notes. Only when the question is about them."),
    describe("save_fact", "Write one short fact in the notebook. Using the name of an existing fact corrects it. "
             "source is the ID of the one document it comes from, which you opened just now, or \"conversation\" "
             "for something this person told you.",
             name={"type": "string"}, text={"type": "string"}, source={"type": "string"}),
    describe("forget_fact", "Remove a fact from the notebook for good. Only when the person asks for it.",
             name={"type": "string"}),
    describe("look_up_calendar", "See the saved calendar entries, and the proposed reminders with their status."),
    describe("propose_reminder", "Propose a hearing reminder. It is not saved until a person approves it. "
             "owner is an ID like 'nisha'. Times look like 2026-01-31T10:00:00+05:30. "
             "source is the document that confirms the hearing, which you opened just now.",
             title={"type": "string"}, owner={"type": "string"}, remind_at={"type": "string"},
             hearing_at={"type": "string"}, location={"type": "string"}, source={"type": "string"}),
    describe("save_approved_reminder", "Save a reminder that a person has already approved.", number={"type": "integer"}),
]
