import json
from openai import OpenAI

STORY = "VAIDH_Agentic_AI_Data_230/story/"

# Part 1: who is asking?
name = input("Who are you? ").strip().lower()
people = {p["actor_id"]: p for p in json.load(open(STORY + "characters.json", encoding="utf-8"))["characters"]}
if name not in people:
    exit("I do not know this person.")
person = people[name]

# Part 2: get the petition
for line in open(STORY + "documents.jsonl", encoding="utf-8"):
    doc = json.loads(line)
    if doc["document_id"] == "matter-a-petition":
        break

# Part 3: the guard. Both checks must pass, before anything is sent to the AI.
right_case = doc["matter"] in person["allowed_matters"]
right_secrecy = doc["visibility"] in person["allowed_visibility"]
if not (right_case and right_secrecy):
    exit("This document is not available to you.")

# Part 4: get your question
question = input("Your question: ")

# Part 5: send both to the AI
client = OpenAI()
response = client.responses.create(
    model="gpt-6-luna",
    instructions="Answer only from the document. If the answer is not there, say so.",
    input=f"Document:\n{doc['text']}\n\nQuestion: {question}",
)

# Part 6: show the answer
print(response.output_text)
