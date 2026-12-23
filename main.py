"""Run this file to talk to the assistant."""
from openai import OpenAI

from memory import Memory
from single_agent import SPEND_LIMIT, ask, spent
from tools import load_people

people = load_people()
name = input("Who are you? ").strip().lower()
if name not in people:
    exit("I do not know this person.")
question = input("Your question: ")

answer, log, used = ask(OpenAI(), people[name], question, Memory())

print("\n--- What the AI did ---")
for step in log:
    print(step["tool"], step["args"])
print("\n--- Answer ---")
print(answer)
print(f"\nAI calls: {used['ai_calls']}. This question cost ${used['dollars']:.4f}. "
      f"Total so far: ${spent():.4f} of ${SPEND_LIMIT:.2f}.")
