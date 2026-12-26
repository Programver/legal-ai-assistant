"""The improved system: it plans first. The checker starts it like this:
    python check.py --output ../../results/proposed.json --agent python ../../agent.py
"""
from assistant.benchmark import main

main("proposed")
