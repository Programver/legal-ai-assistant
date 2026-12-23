"""The tools the AI may use. Every tool call goes through Tools.run()."""
import json
from functools import cache

import numpy as np

DATA = "VAIDH_Agentic_AI_Data_230/"
MAX_TOOL_CALLS = 40
NOT_AVAILABLE = "This document is not available to you."  # same words if it is hidden or does not exist


# ---- loading the supplied files (each is read only once) ----

def read_lines(path):
    with open(DATA + path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


@cache
def load_people():
    with open(DATA + "story/characters.json", encoding="utf-8") as f:
        return {p["actor_id"]: p for p in json.load(f)["characters"]}


@cache
def load_client_documents():
    """Only the documents that exist at the start of the story. Later ones have not arrived yet."""
    with open(DATA + "story/initial_workspace.json", encoding="utf-8") as f:
        arrived = {(d["document_id"], d["version"]) for d in json.load(f)["documents"]}
    return {d["document_id"]: d for d in read_lines("story/documents.jsonl")
            if (d["document_id"], d["version"]) in arrived}


@cache
def load_judgments():
    """The same text version that the search uses, so a position given by the search points to the right place."""
    return {j["document_id"]: j for j in read_lines("rag/plain/documents.jsonl")}


@cache
def load_search():
    """The 3,262 text pieces, their saved numbers, and the model that turns a question into numbers."""
    from sentence_transformers import SentenceTransformer
    with open(DATA + "rag/encoder.json", encoding="utf-8") as f:
        settings = json.load(f)
    model = SentenceTransformer(settings["model_id"], device="cpu",
                                revision=settings["compatible_query_encoder_revision"])
    vectors = np.load(DATA + "rag/plain/embeddings.npy")
    vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    return read_lines("rag/plain/chunks.jsonl"), vectors, model


# ---- the guard ----

def may_read(person, doc):
    """Both must be true: the right case, and an allowed secrecy level."""
    return doc["matter"] in person["allowed_matters"] and doc["visibility"] in person["allowed_visibility"]


# ---- the tools ----

class Tools:
    def __init__(self, person):
        self.person = person
        self.log = []  # every tool call, in order

    def run(self, name, args):
        """Run one tool, and write down what happened."""
        tools = {"list_client_documents": self.list_client_documents,
                 "read_client_document": self.read_client_document,
                 "search_judgments": self.search_judgments,
                 "read_judgment": self.read_judgment}
        if len(self.log) >= MAX_TOOL_CALLS:
            return "The tool limit is used up. Answer with what you have."
        try:
            result = tools[name](**args)
        except (KeyError, TypeError, ValueError) as e:  # the AI asked for something that does not work
            result = f"Tool error: {type(e).__name__}: {e}"
        self.log.append({"tool": name, "args": args, "result": result})
        return result

    def list_client_documents(self):
        return [{"document_id": d["document_id"], "version": d["version"]}
                for d in load_client_documents().values() if may_read(self.person, d)]

    def read_client_document(self, document_id):
        doc = load_client_documents().get(document_id)
        if doc is None or not may_read(self.person, doc):
            return NOT_AVAILABLE
        return {"document_id": document_id, "version": doc["version"], "text": doc["text"]}

    def search_judgments(self, query):
        """Find the 5 judgments whose text is closest in meaning to the question."""
        chunks, vectors, model = load_search()
        scores = vectors @ model.encode(query, normalize_embeddings=True)
        found = {}
        for i in np.argsort(-scores):
            c = chunks[i]
            if c["document_id"] not in found:  # only the best piece of each judgment
                found[c["document_id"]] = {"document_id": c["document_id"], "score": round(float(scores[i]), 3),
                                           "title": load_judgments()[c["document_id"]]["title"],
                                           "start": c["source_start"], "text": c["text"]}
            if len(found) == 5:
                return list(found.values())

    def read_judgment(self, document_id, start=0):
        """Read 6,000 characters of a judgment, beginning at `start`."""
        j = load_judgments().get(document_id)
        if j is None:
            return "There is no judgment with this ID."
        return {"document_id": document_id, "title": j["title"], "date": j["decision_date"], "start": start,
                "total_length": len(j["text"]), "text": j["text"][start:start + 6000]}


# ---- how the tools are described to the AI ----

def describe(name, description, **inputs):
    return {"type": "function", "name": name, "description": description, "strict": True,
            "parameters": {"type": "object", "properties": inputs, "required": list(inputs),
                           "additionalProperties": False}}


TOOL_LIST = [
    describe("list_client_documents", "List the client documents this person may read."),
    describe("read_client_document", "Read one client document.", document_id={"type": "string"}),
    describe("search_judgments", "Search 230 public court judgments by meaning. Returns the 5 closest passages. "
             "Each is only a small piece; start says where it sits in the judgment.",
             query={"type": "string"}),
    describe("read_judgment", "Read part of a court judgment (6,000 characters from start). To read around a search result, "
             "begin a little before its start.",
             document_id={"type": "string"}, start={"type": "integer"}),
]
