"""Who the people are, and what each of them may see."""
import json
from functools import cache

from assistant.memory import DATA


@cache
def load_people():
    with open(DATA + "story/characters.json", encoding="utf-8") as f:
        return {p["actor_id"]: p for p in json.load(f)["characters"]}


def may_read(person, record):
    """Both must be true: the right case, and an allowed secrecy level."""
    return record["matter"] in person["allowed_matters"] and record["visibility"] in person["allowed_visibility"]
