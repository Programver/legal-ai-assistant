"""Run this file to talk to the assistant."""
from openai import OpenAI

from single_agent import ask
from tools import load_people

people = load_people()
name = input("Who are you? ").strip().lower()
if name not in people:
    exit("I do not know this person.")
question = input("Your question: ")

answer, log, used = ask(OpenAI(), people[name], question)

print("\n--- What the AI did ---")
for step in log:
    print(step["tool"], step["args"])
print("\n--- Answer ---")
print(answer)
print("\n", used)
