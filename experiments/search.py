"""How good is the search alone? No OpenAI is used.

    python experiments/search.py pool     # run every method (or one: pool "words"), and list the judgments that somebody has to check
    python experiments/search.py score    # count how many of the right judgments each method finds

The questions and methods were saved to git before the first run. The right judgments are in search_labels.json. They were
chosen from a mixed list that does not say which method found what.
"""
import json
import random
import re
import sqlite3
import sys
import time
from functools import cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from tools import DATA, load_judgments, load_search, read_lines  # noqa: E402

LABELS = Path(__file__).parent / "search_labels.json"
RESULTS = ROOT / "results" / "development" / "search"

QUESTIONS = {  # topic: [everyday words, legal words]
    "certificate": ["A contractor signed a paper saying nothing more was owed to it. Can it still ask for the rest of its money?",
                    "no dues certificate or discharge voucher signed under coercion, whether full and final settlement bars further claim"],
    "past wages": ["Which past wages must an employer pay when it treated an employee wrongly?",
                   "entitlement to back wages or arrears of pay, employee, relief granted"],
    "dying words": ["Can someone be convicted because of what the victim said before dying?",
                    "conviction based on dying declaration, reliability and corroboration"],
    "sale of land": ["When will a court force a seller to complete an agreed sale of land?",
                     "decree of specific performance of agreement to sell immovable property"],
    "no eyewitness": ["Can an accused be convicted of murder when nobody saw the crime?",
                      "murder conviction on circumstantial evidence, complete chain of circumstances"],
    "tenant": ["When can a landlord make a tenant leave?",
               "eviction of tenant under rent control act, grounds for eviction"],
    "detention": ["When is it unlawful to hold a person without a trial, only to prevent future acts?",
                  "preventive detention order, grounds of detention, delay in considering representation"],
    "insurance": ["When must an insurance company pay a claim that it has refused?",
                  "repudiation of claim by insurer, breach of policy condition, liability of insurance company"],
    "election": ["When is an election cancelled because a candidate did something wrong?",
                 "election petition, corrupt practice, election of returned candidate declared void"],
    "seniority": ["Who ranks higher when government employees joined in different ways?",
                  "inter se seniority between direct recruits and promotees in service"],
    "reservation": ["How many posts or seats may be kept for disadvantaged groups?",
                    "reservation for scheduled castes, scheduled tribes and backward classes in posts or admissions"],
    "pension": ["When does a retired employee have a right to a pension?",
                "entitlement to pension, qualifying service, retired employee"],
}


@cache
def vectors(version):
    v = np.load(DATA + f"rag/{version}/embeddings.npy")
    return read_lines(f"rag/{version}/chunks.jsonl"), v / np.linalg.norm(v, axis=1, keepdims=True)


@cache
def words_index():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE pieces USING fts5(id UNINDEXED, text, tokenize='porter')")
    db.executemany("INSERT INTO pieces VALUES(?,?)", [(c["document_id"], c["text"]) for c in vectors("plain")[0]])
    return db


@cache
def reranker(name):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(name, device="cpu", max_length=512)


SMALL, BIG = "cross-encoder/ms-marco-MiniLM-L6-v2", "BAAI/bge-reranker-v2-m3"


# Every method gives all judgments it knows, best first: a list of (judgment ID, its best piece of text).

def meaning(q, version="plain"):
    chunks, v = vectors(version)
    best = {}
    for i in np.argsort(-(v @ load_search()[2].encode(q, normalize_embeddings=True))):
        best.setdefault(chunks[i]["document_id"], chunks[i]["text"])
    return list(best.items())


def words(q):
    query = " OR ".join(f'"{w}"' for w in re.findall(r"\w+", q.lower()))
    best = {}
    for i, text in words_index().execute("SELECT id, text FROM pieces WHERE pieces MATCH ? ORDER BY bm25(pieces)", (query,)):
        best.setdefault(i, text)
    return list(best.items())


def both(q):
    """Meaning and words together: a judgment that is high in either list comes up."""
    points, text = {}, {}
    for found in (meaning(q), words(q)):
        for place, (i, t) in enumerate(found, 1):
            points[i] = points.get(i, 0) + 1 / (60 + place)
            text.setdefault(i, t)
    return [(i, text[i]) for i in sorted(points, key=lambda i: -points[i])]


def reranked(q, first, model=SMALL, length=50):
    shortlist = first(q)[:length]
    scores = reranker(model).predict([(q, text) for _, text in shortlist])
    return [shortlist[i] for i in np.argsort(-scores)]


METHODS = {
    "meaning, plain (now)": meaning,
    "meaning, metadata": lambda q: meaning(q, "metadata"),
    "words": words,
    "meaning + words": both,
    "meaning, 50 re-ranked": lambda q: reranked(q, meaning),
    "meaning + words, 50 re-ranked": lambda q: reranked(q, both),
    # Added after seeing the scores above, because the small model may simply be too weak. Only 20, because it is slow.
    "meaning, 20 re-ranked by a big model": lambda q: reranked(q, meaning, BIG, 20),
}


def pool(only=None):
    methods = {only: METHODS[only]} if only else METHODS
    for warm_up in methods.values():
        warm_up("warm up")  # loading the models is not part of the time
    runs = []
    for topic, wordings in QUESTIONS.items():
        for style, q in zip(("everyday", "legal"), wordings):
            for name, method in methods.items():
                began = time.perf_counter()
                order = [i for i, _ in method(q)]
                runs.append({"topic": topic, "style": style, "method": name, "seconds": round(time.perf_counter() - began, 3),
                             "order": order})
    RESULTS.mkdir(parents=True, exist_ok=True)
    if only:  # one more method: the answer key stays as it is
        old = json.loads((RESULTS / "orders.json").read_text())
        runs = [r for r in old if r["method"] != only] + runs
        (RESULTS / "orders.json").write_text(json.dumps(runs), encoding="utf-8")
        return
    (RESULTS / "orders.json").write_text(json.dumps(runs), encoding="utf-8")
    to_check = {t: sorted({i for r in runs if r["topic"] == t for i in r["order"][:5]}) for t in QUESTIONS}
    for ids in to_check.values():
        random.Random(1).shuffle(ids)
    (RESULTS / "to_check.json").write_text(json.dumps(to_check, indent=1), encoding="utf-8")
    print({t: len(ids) for t, ids in to_check.items()})


def score():
    right = json.loads(LABELS.read_text())
    runs = json.loads((RESULTS / "orders.json").read_text())
    print(f"{sum(map(len, right.values()))} right judgments for {len(right)} topics, among {len(load_judgments())}")
    print("| Method | Everyday words, top 5 | Legal words, top 5 | Both, top 5 | Both, top 10 | Both, top 50 | Seconds per search |")
    print("|---|---|---|---|---|---|---|")
    for name in METHODS:
        mine = [r for r in runs if r["method"] == name]

        def found(top, style=None):
            some = [r for r in mine if style in (None, r["style"])]
            hits = sum(len(set(r["order"][:top]) & set(right[r["topic"]])) for r in some)
            return f"{hits} of {sum(len(right[r['topic']]) for r in some)}"
        print(f"| {name} | {found(5, 'everyday')} | {found(5, 'legal')} | {found(5)} | {found(10)} | {found(50)} | "
              f"{np.mean([r['seconds'] for r in mine]):.2f} |")


if __name__ == "__main__":
    {"pool": pool, "score": score}[sys.argv[1]](*sys.argv[2:])
