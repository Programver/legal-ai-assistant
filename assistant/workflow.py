"""What the assistant does when new documents arrive, before anybody asks. There are three ways:

    reactive    nothing: it waits for the next question
    proactive   the AI reviews every new document
    adaptive    our code first decides whether a review is worth it. Only then does the AI look

We chose proactive: it is simple and skips no document. The other two stay for the comparison.
A review may correct facts, propose a reminder and write down next steps. It can never approve or save a reminder.
"""
import json

from assistant.guard import may_read
from assistant.memory import story_document
from assistant.planner import record
from assistant.single_agent import ask
from assistant.tools import TOOL_LIST, Tools

MAX_REVIEW_CALLS = 8

RULES = """

NOBODY ASKED A QUESTION NOW. New documents have arrived, and you review what they change. For this review only:
- Read each new document. Compare it with the notebook and with the calendar and its proposals.
- Correct saved facts that are no longer right, and save a new fact if the case needs it. Leave the others alone.
- If a court notice sets or moves a hearing and the notebook gives the rule for the reminder's time, propose the reminder now.
  If the notebook gives no such rule, do not choose a time yourself: make it a next step of the kind "ask".
- Next steps: only what these documents make necessary now. Do not repeat what the notebook already has.
  Often nothing is needed. Then give an empty list: people stop reading an assistant that always says something.
- owner is the ID of a person, and due is a date, only if a document or the notebook says so. Otherwise null."""

TOOLS = [t for t in TOOL_LIST if t["name"] in ("list_client_documents", "read_client_document", "look_up_calendar",
                                              "save_fact", "propose_reminder")]
TEXT, MAYBE = {"type": "string"}, {"type": ["string", "null"]}
REVIEW = {"type": "json_schema", "name": "review", "strict": True, "schema": record(
    what_changed=TEXT,
    next_steps={"type": "array", "items": record(
        title=TEXT, what=TEXT, kind={"type": "string", "enum": ["do", "ask"]}, owner=MAYBE, due=MAYBE,
        urgency={"type": "string", "enum": ["today", "this week", "later"]},
        waits_for={**MAYBE, "description": "what must happen first"},
        source={"type": "string", "description": "the ID of the document that makes this necessary"})})}


def built_on_older_version(tools, document_id):
    """Saved facts, reminders and open proposals that came from an earlier version of this document."""
    def old(sources):
        return any(s.split("@")[0] == document_id for s in sources) and tools.memory.is_outdated(sources)
    found = [f"fact: {f['name']}" for f in tools.readable_facts() if f["visibility"] != "lawyer_private" and old(f["sources"])]
    for table in ("calendar", "proposals"):
        for row in tools.actions.rows(table, tools.person):
            if old(json.loads(row["sources"])) and row.get("status") not in ("rejected", "replaced", "saved"):
                tools.saw(row)
                found.append(f"reminder: {row['event']}" if table == "calendar" else f"proposal: {row['number']} ({row['status']})")
    return found


def worth_a_review(kind, affected):
    """The decision of the adaptive way, without AI. When unsure, it reviews."""
    if affected:
        return True, "something saved was built on an older version of it"
    if kind == "client_message":
        return False, "an informal message, and nothing saved depends on it. It is there when somebody asks"
    return True, "a new formal document"


def react(client, person, arrived, memory, way, file, today):
    """arrived: a list of (document ID, version) that are in the office already. Returns what was decided and done."""
    tools, decisions = Tools(person, memory), []
    for document_id, version in arrived:
        document = story_document(document_id, version)
        if not may_read(person, document):
            continue
        affected = built_on_older_version(tools, document_id)
        review, why = worth_a_review(document.get("kind"), affected)
        if way != "adaptive":
            review, why = way == "proactive", f"the {way} way always does this"
        decisions.append({"document": f"{document_id}@{version}", "affected": affected, "review": review, "why": why})
    chosen = [{k: d[k] for k in ("document", "affected")} for d in decisions if d["review"]]
    if not chosen:
        return {"decisions": decisions, "review": None}

    text, _, _ = ask(client, person, f"Today is {today}. These documents have just arrived, with the saved things that were built on "
                     f"an older version of them: {json.dumps(chosen)}", memory, file=file, tools=tools, more_rules=RULES,
                     tool_list=TOOLS, max_calls=MAX_REVIEW_CALLS, answer_format=REVIEW)
    review, _ = json.JSONDecoder().raw_decode(text)
    for s in review["next_steps"]:  # kept in the notebook, so the next person sees them, also after a restart
        s["saved"] = tools.save_fact(f"next step: {s['title']}", f"{s['what']} (kind: {s['kind']}, owner: {s['owner'] or 'not decided'}, "
                                     f"due: {s['due'] or 'not decided'}, urgency: {s['urgency']}, "
                                     f"waits for: {s['waits_for'] or 'nothing'})", s["source"])
    return {"decisions": decisions, "review": review}
