"""Run this file to talk to the assistant."""
import json
from datetime import datetime

from openai import OpenAI

from assistant.actions import Actions
from assistant.guard import load_people
from assistant.lessons import learn
from assistant.memory import Memory
from assistant.single_agent import LOG_FOLDER, SPEND_LIMIT, ask, spent

people = load_people()
name = input("Who are you? ").strip().lower()
if name not in people:
    exit("I do not know this person.")
question = input("Your question: ")

memory = Memory()
file = LOG_FOLDER / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{name}.json"
answer, log, used = ask(OpenAI(max_retries=0), people[name], question, memory, file=file)

print("\n--- What the AI did ---")
for step in log:
    print(step["tool"], step["args"])
print("\n--- Answer ---")
print(answer)
print(f"\nAI calls: {used['ai_calls']}. This question cost ${used['dollars']:.4f}. "
      f"Total so far: ${spent():.4f} of ${SPEND_LIMIT:.2f}.")

# Looking back: is there a general lesson for later cases?
learned = learn(OpenAI(max_retries=0), memory, json.loads(file.read_text(encoding="utf-8")), file.name)
if learned["suggested"]:
    print("\nThe AI suggests a lesson:", learned["answer"]["lesson"])

# Approving is done here by the person, never by the AI.
if people[name]["may_approve_story_sandbox_actions"]:
    for lesson in memory.lessons("waiting"):
        print("\nA lesson for all later cases waits for your approval:", lesson["text"])
        decision = input("Keep it? (yes / no / later) ").strip().lower()
        if decision == "yes":
            memory.keep_lesson(lesson["number"])
        if decision == "no":
            memory.unlearn(lesson["number"])
    actions = Actions(memory)
    for p in actions.look_up(people[name])["proposals"]:
        if p["status"] == "waiting" and not p["source_has_changed"]:
            print("\nWaiting for your approval:", p)
            decision = input("Approve? (yes / no / later) ").strip().lower()
            if decision in ("yes", "no"):
                print(actions.decide(people[name], p["number"], decision == "yes"))
            if decision == "yes":
                print(actions.save(people[name], p["number"]))
