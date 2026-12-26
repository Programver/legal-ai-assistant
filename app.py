"""The page of the assistant. Start it with: streamlit run app.py

It only shows what the other files do: ask (single_agent.py, with the reviewer of planner.py), approve (actions.py), react to new
documents (workflow.py) and remember (memory.py). A person clicks "Approve". The AI has no tool for that.
There is no login: whoever uses this practice page chooses who they are.
"""
import json
import os
from datetime import datetime
from pathlib import Path

import openai
import streamlit as st

from assistant.actions import Actions
from assistant.guard import load_people, may_read
from assistant.lessons import learn
from assistant.memory import DATA, Memory
from assistant.single_agent import LOG_FOLDER, SPEND_LIMIT, ask, spent
from assistant.tools import Tools, read_lines
from assistant.workflow import react

OFFICE = Path(os.environ.get("OFFICE_FILE", Path(__file__).parent / "case.db"))  # everything that is saved
OWN = "Write my own question"


def day(iso):
    return f"{datetime.fromisoformat(iso):%-d %B %Y}"


def when(iso):
    return f"{datetime.fromisoformat(iso):%-d %B %Y, %H:%M}"


@st.cache_data
def story():
    """The people's messages, and the documents that arrive one after another. `reader` was active last: the AI works for them."""
    messages, arrivals, reader = {r["request_id"]: r for r in read_lines("story/requests.jsonl")}, [], None
    for e in read_lines("story/events.jsonl"):
        if e["type"] == "deliver_request":
            reader = messages[e["request_id"]]["actor_id"]
        if e["type"] == "add_documents":
            arrivals.append({"documents": [(d["document_id"], d["version"]) for d in e["documents"]], "date": e["logical_time"], "reader": reader})
    return [m for m in messages.values() if m["kind"] == "request"], arrivals


def full_text(message):
    """The message, with the passage that is linked in it."""
    linked = [f"\n\nLinked passage, {c['document_id']} from character {c['start']}: \"{c['text']}\"" for c in message.get("cited_evidence", [])]
    return message["text"] + "".join(linked)


def log_file(name):
    return LOG_FOLDER / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{name}.json"


def working(what, job):
    """Runs a job that uses the AI. A problem is shown on the page, and nothing that was saved is lost."""
    try:
        with st.spinner(f"{what} This can take a minute or two. Please do not click anything."):
            return job(openai.OpenAI(max_retries=0))
    except (openai.OpenAIError, RuntimeError, ValueError) as e:
        st.error(f"It did not work: {e}")


def plain(text):
    return text.replace("$", "\\$")  # or the page takes it for a formula


def show(title, rows):
    st.write(f"**{title}**")
    if rows:
        st.table(rows)
    else:
        st.write("Nothing here that you may see.")


st.set_page_config(page_title="Law office assistant", layout="wide")
memory = Memory(OFFICE)
actions, people = Actions(memory), load_people()
messages, arrivals = story()
arrived = [a for a in arrivals if all(memory.document(*d) for d in a["documents"])]
coming = [a for a in arrivals if a not in arrived]
today = day(arrived[-1]["date"] if arrived else messages[0]["issued_at"])
answers = st.session_state.setdefault("answers", {})  # person -> the last answer. Nobody sees the answer of somebody else

# ---- left ----
with st.sidebar:
    st.header("Law office assistant")
    name = st.selectbox("Who are you?", list(people), format_func=lambda n: f"{people[n]['name']}, {people[n]['role']}")
    st.write(f"Day in the story: **{today}**")
    with st.expander("Start again"):
        sure = st.checkbox("Yes, delete everything that was saved")
        if st.button("Back to the start of the story", disabled=not sure):
            memory.db.close()
            OFFICE.unlink()
            st.session_state.clear()
            st.rerun()
    st.markdown("""**What you find here**
- **Ask**: ask a question or choose a message from the story. The answer names its sources.
- **Approvals**: reminders and lessons wait here for a yes or no. Only Nisha can decide.
- **New documents**: let the next document arrive. The assistant reads it and says what changes. You can also read all documents that you may see.
- **Notebook**: what the assistant remembers, where it comes from, and the calendar.""")
    st.caption(f"Spent on the AI so far: \\${spent():.2f} of \\${SPEND_LIMIT:.2f}")
person = people[name]
in_team = may_read(person, {"matter": "A", "visibility": "team_internal"})
message = st.empty()  # always here, also without a message: otherwise the page jumps back to the first tab
if done := st.session_state.pop("done", None):
    message.success(done)

ask_tab, approve_tab, news_tab, notebook_tab = st.tabs(["Ask", "Approvals", "New documents", "Notebook"])

# ---- 1. ask ----
with ask_tab:
    mine = {f"{day(m['issued_at'])}: {m['text'][:90]}...": m for m in messages if m["actor_id"] == name}
    choice = st.selectbox("Messages from the story", [OWN, *mine], key=f"choice-{name}")
    question = st.text_area("Your question", full_text(mine[choice]) if choice in mine else "", height=130, key=f"question-{name}-{choice}")
    if st.button("Ask", type="primary", disabled=not question.strip()):
        file = log_file(name)
        if working("The assistant is working.", lambda ai: ask(ai, person, f"Today is {today}. {question}", memory, system="adaptive", file=file)):
            answers[name] = json.loads(file.read_text(encoding="utf-8"))
            working("It looks back at its work.", lambda ai: learn(ai, memory, answers[name], file.name))
            st.rerun()
    if run := answers.get(name):
        st.subheader("Answer")
        st.caption(plain(run["question"][:200]))
        st.markdown(plain(run["answer"]))
        with st.expander("What the assistant did"):
            for e in run["events"]:
                if e["event"] == "review":
                    st.write(f"**The reviewer said:** {plain(e['reason'])}")
                if e["event"] == "step_started":
                    st.write(f"**A helper got this task:** {plain(e['task'])}")
            st.table([{"Tool": s["tool"], "Input": json.dumps(s["args"], ensure_ascii=False)[:150]} for s in run["steps"]])
            st.caption(f"{run['used']['ai_calls']} AI calls, {run['seconds']:.0f} seconds, \\${run['used']['dollars']:.4f}")

# ---- 2. approvals: only a person can do this ----
with approve_tab:
    if not person["may_approve_story_sandbox_actions"]:
        st.info("You cannot approve anything. In this office, Nisha does.")
    else:
        waiting = [p for p in actions.look_up(person)["proposals"] if p["status"] == "waiting"]
        suggested = memory.lessons("waiting")
        if not waiting and not suggested:
            st.info("Nothing is waiting for you.")
        for p in waiting:
            with st.container(border=True):
                st.write(f"**Reminder: {p['title']}**")
                st.write(f"For {p['owner']} on **{when(p['remind_at'])}**. The hearing is on {when(p['hearing_at'])}, {p['location']}. "
                         f"Source: {', '.join(p['sources'])}")
                if p.get("replaces"):
                    st.write(f"It replaces the saved reminder {', '.join(p['replaces'])}.")
                if p["source_has_changed"]:
                    st.warning("Its source has changed since then, so it cannot be approved any more.")
                yes, no, _ = st.columns([1, 1, 6])
                if yes.button("Approve", key=f"yes-{p['number']}", type="primary", disabled=p["source_has_changed"]):
                    said = actions.decide(person, p["number"], True)
                    st.session_state["done"] = f"{said} {actions.save(person, p['number'])}"
                    st.rerun()
                if no.button("Reject", key=f"no-{p['number']}"):
                    st.session_state["done"] = actions.decide(person, p["number"], False)
                    st.rerun()
        for x in suggested:
            with st.container(border=True):
                st.write(f"**Lesson for all later work:** {plain(x['text'])}")
                yes, no, _ = st.columns([1, 1, 6])
                if yes.button("Keep it", key=f"keep-{x['number']}", type="primary"):
                    memory.keep_lesson(x["number"])
                    st.rerun()
                if no.button("Delete it", key=f"delete-{x['number']}"):
                    memory.unlearn(x["number"])
                    st.rerun()
        if kept := memory.lessons("approved"):
            st.write("**Lessons in use**")
            for x in kept:
                text, button = st.columns([7, 1])
                text.write(plain(x["text"]))
                if button.button("Remove", key=f"remove-{x['number']}"):
                    memory.unlearn(x["number"])
                    st.rerun()

# ---- 3. new documents: they arrive, and the assistant reacts before anybody asks ----
with news_tab:
    if in_team and coming:
        names = ", ".join(f"{d} ({v})" for d, v in coming[0]["documents"])
        st.write(f"Next in the story, on {day(coming[0]['date'])}: **{names}**")
        if st.button("Let it arrive", type="primary"):
            for d in coming[0]["documents"]:
                memory.arrive(*d)
            st.session_state["reaction"] = working("The assistant reads the new documents.", lambda ai: react(
                ai, people[coming[0]["reader"]], coming[0]["documents"], memory, "proactive", log_file("new-documents"), day(coming[0]["date"])))
            if st.session_state["reaction"]:
                st.rerun()
    if in_team and (reaction := st.session_state.get("reaction")):
        with st.container(border=True):
            st.write("**What the assistant noticed, without being asked**")
            st.markdown(plain(reaction["review"]["what_changed"]))
            for s in reaction["review"]["next_steps"]:
                st.write(f"- **{plain(s['title'])}** ({s['urgency']}): {plain(s['what'])}")
    st.write("**Documents you may see**")
    tools = Tools(person, memory)
    for d in tools.list_client_documents():
        with st.expander(f"{d['document_id']} ({d['version']})"):
            st.text(tools.read_client_document(d["document_id"])["text"])

# ---- 4. notebook ----
with notebook_tab:
    facts = [f for f in memory.facts() if may_read(person, f)]
    seen = actions.look_up(person)
    show("Saved facts", [{"Name": f["name"], "Fact": plain(f["text"]), "Source": ", ".join(f["sources"]) or f"said by {f['saved_by']}",
                          "Status": "OUTDATED" if f["outdated"] else "ok"} for f in facts])
    show("Calendar", [{"Entry": e["event"], "Title": e["title"], "For": e["owner"], "When": when(e["remind_at"])} for e in seen["calendar"]])
    show("Proposed reminders", [{"Number": p["number"], "For": p["owner"], "When": when(p["remind_at"]), "Hearing": when(p["hearing_at"]),
                                 "Status": p["status"]} for p in seen["proposals"]])
