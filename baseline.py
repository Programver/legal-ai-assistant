"""The simple system: one AI in a loop. The checker starts it like this:
    python check.py --output ../../results/baseline.json --agent python ../../baseline.py
"""
from assistant.benchmark import main

main("baseline")
