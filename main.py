"""Run this file to talk to the assistant."""
from openai import OpenAI

from actions import Actions
from guard import load_people
from memory import Memory
from single_agent import SPEND_LIMIT, ask, spent

people = load_people()
name = input("Who are you? ").strip().lower()
if name not in people:
    exit("I do not know this person.")
question = input("Your question: ")

memory = Memory()
answer, log, used = ask(OpenAI(max_retries=0), people[name], question, memory)

print("\n--- What the AI did ---")
for step in log:
    print(step["tool"], step["args"])
print("\n--- Answer ---")
print(answer)
print(f"\nAI calls: {used['ai_calls']}. This question cost ${used['dollars']:.4f}. "
      f"Total so far: ${spent():.4f} of ${SPEND_LIMIT:.2f}.")

# Approving is done here by the person, never by the AI.
if people[name]["may_approve_story_sandbox_actions"]:
    actions = Actions(memory)
    for p in actions.look_up(people[name])["proposals"]:
        if p["status"] == "waiting" and not p["source_has_changed"]:
            print("\nWaiting for your approval:", p)
            decision = input("Approve? (yes / no / later) ").strip().lower()
            if decision in ("yes", "no"):
                print(actions.decide(people[name], p["number"], decision == "yes"))
            if decision == "yes":
                print(actions.save(people[name], p["number"]))
