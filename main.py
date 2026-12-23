import json
from openai import OpenAI

# Part 1: get the petition
for line in open("VAIDH_Agentic_AI_Data_230/story/documents.jsonl", encoding="utf-8"):
    doc = json.loads(line)
    if doc["document_id"] == "matter-a-petition":
        break

# Part 2: get your question
question = input("Your question: ")

# Part 3: send both to the AI
client = OpenAI()
response = client.responses.create(
    model="gpt-6-luna",
    instructions="Answer only from the document. If the answer is not there, say so.",
    input=f"Document:\n{doc['text']}\n\nQuestion: {question}",
)

# Part 4: show the answer
print(response.output_text)
