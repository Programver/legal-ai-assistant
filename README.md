# Legal AI assistant

An assistant for a small law office, made for the VAIDH Agentic AI Developer assignment. It reads client documents, researches 230 public
court judgments, remembers facts with their sources, prepares reminders for approval, and reacts when a new document arrives.

The assistant uses the OpenAI model `gpt-6-luna`. All people, clients and documents in the story are fictional. This is a prototype and gives no legal advice.

**Demo video:** https://youtu.be/GcnWIPb2wEI

## Start

You need Python 3.11 or newer (made with 3.13) and an OpenAI key. A normal computer without a graphics card is enough. We used Linux with 4 CPU
cores. The first search downloads the free model `BAAI/bge-m3` (a few GB), so it takes some minutes. Later searches are fast.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Write your key into `.env`, then load it (once in every new terminal) and open the page:

```bash
set -a; source .env; set +a
streamlit run app.py
```

There is also a small version for the terminal: `python main.py`.

### Try the story on the page

| Step | Who | What to do |
|---|---|---|
| 1 | Nisha | "New documents": let the documents of 7 and 8 April arrive |
| 2 | Dev | "Ask": choose the message of 8 April about the reminder |
| 3 | Nisha | "Approvals": approve the reminder |
| 4 | Nisha | "New documents": the hearing moves. The assistant prepares a corrected reminder by itself. Approve it |
| 5 | Dev | "Ask": "Has the reminder been saved?" |
| 6 | Farah | "Ask": tries to open the brief of another client and gets nothing |

### Screenshots

From a test of the whole story in a real browser with the real AI, on 26 December 2026.

**1. Dev asks for a reminder.** The answer names its sources and says that the reminder waits for approval.

![Dev asks for a reminder](screenshots/1_ask.png)

**2. The court moves the hearing.** The assistant notices it without being asked and prepares a corrected reminder.

![The assistant reacts to a new court notice](screenshots/2_new_document.png)

**3. Nisha decides.** Only a person can approve a reminder or a lesson.

![A reminder and a lesson wait for approval](screenshots/3_approvals.png)

**4. Dev checks.** The assistant looks in the calendar and does not create a second reminder.

![Dev asks if the reminder is saved](screenshots/4_check.png)

**5. Farah works on another case** and gets nothing about Aster.

![Farah gets no access](screenshots/5_no_access.png)

**6. The notebook.** Every fact has its source and shows if it is outdated.

![The notebook with saved facts](screenshots/6_notebook.png)

During this test the assistant had one small extra text for the AI, the fix for C11 that we undid later. The page works the same. Only the short
explanation of the four areas, on the left side, was added after these pictures.

### Start again, or go on

- **Go on after a stop or a crash:** just start the page again. Everything that was saved is in `case.db`, and nothing is saved twice.
- **Start the story again:** "Start again" on the left side of the page, or delete `case.db`.
- **The benchmark** makes a new office for every run in `runs/`. This folder can be deleted.
- **Money:** all runs together stop at $1.50 (`SPEND_LIMIT` in `assistant/single_agent.py`). The file `.spent` counts. Delete it to start at zero.

## How it works

```
question -> guard: what may this person see? -> agent with tools -> draft -> reviewer -> no gap: answer
                                                                       |
                                                                       +-> gaps: up to 4 helpers -> final answer
```

My drawing of the design. The dashed line separates the AI from the code and the people. A star marks a safety check by code or by a person.

![D1, my drawing of the final design](drawings/D1_final_design.jpg)

- **Agent:** one AI in a loop. It chooses the tools itself, at most 20 AI calls for a question.
- **Reviewer:** compares the draft with the question and with what was really done. It sends helpers only for real gaps.
- **Guard:** code, not the AI, checks the case and the secrecy level of everything that is read.
- **Memory:** single facts with source and version. When a document gets a new version, its old facts are marked OUTDATED.
- **Approval:** the AI can only propose. A person approves exactly this text. If the source changes, the approval is not valid any more.
- **New documents:** the assistant reviews each one before anybody asks.
- **Lessons:** the assistant looks back at its work and may suggest a lesson. It is used only after a person says yes.

**What you start** (main folder):

| File | What it does |
|---|---|
| `app.py`, `main.py` | the page, and the version for the terminal |
| `agent.py`, `baseline.py` | the final system and the simple agent, started by the benchmark |

**The code of the assistant** (`assistant/`):

| File | What it does |
|---|---|
| `guard.py`, `tools.py` | who may see what, and the tools of the assistant |
| `single_agent.py`, `planner.py` | the loop of one agent, and draft + reviewer + helpers (LangGraph) |
| `memory.py`, `actions.py`, `lessons.py` | documents and facts, calendar and approvals, learned lessons (SQLite) |
| `investigate.py`, `workflow.py` | three ways to investigate, three ways to react to new documents |
| `memory_ways.py` | the other three memories, for the comparison |
| `evaluators.py`, `improve.py` | three automatic checkers, and the prompt improver |
| `benchmark.py`, `sandbox.py` | the 12 benchmark cases, with their own small tools |

**The rest:**

| Folder | What is in it |
|---|---|
| `prompts/` | the versions of the rules for the benchmark |
| `experiments/`, `results/`, `logs/` | the experiments, their results, and early practice questions |
| `screenshots/` | the pictures above |
| `drawings/` | the hand-drawn design |
| `tests/` | 139 tests with a pretend AI. They need no key and cost nothing: `python -m pytest -q` |
| `VAIDH_Agentic_AI_Data_230/` | the data of the assignment, unchanged |

The page and the benchmark use the same agent, reviewer and helpers. Only the tools and the rules are different.

## Results

Every measured run is in [results/results.csv](results/results.csv). Failed runs are included. Most comparisons have only one to three runs for
each cell, so small differences can be luck. Each folder has a README with the hypothesis, the settings, all results and the limits.

**The 36 final runs** ([details](results/final/README.md)):

| | Simple agent | With reviewer and helpers |
|---|---|---|
| 12 cases | 11 of 12 | 11 of 12 |
| C10 and C12, three times each | 6 of 6 | 6 of 6 |
| Cost of the 12 cases | $0.0111 | $0.0165 |

Both failed only C11. So on these small cases the reviewer costs about 50% more and brings nothing.

| Experiment | What we found |
|---|---|
| Task 1: [planning first](results/development/task1/README.md), [reviewer](results/development/task1_reviewer/README.md) | A plan before the work did not help. The reviewer passed 44 of 49 checks, the simple agent 39, for 2.6 times the cost. 4 of these 5 checks come from one run |
| Task 2: [memory](results/development/task2/README.md) | Our notebook gave 14 of 14 needed points. Summary and search gave an outdated date without a warning. The notebook needs the most tokens |
| Task 3: [investigation](results/development/task3/README.md) | "Repeat until the gaps are closed" did best and cost the most. Two sides with a referee did worst, against our expectation |
| Task 4: [new documents](results/development/task4/README.md) | Proactive and adaptive found the needed action before the request. Adaptive missed one useful message, so we chose proactive |
| Task 5: [rules](results/development/task5/README.md) | Practice: static 31, manual 33, automatic 34 of 36. New tasks: 15, 17 and 16 of 18 |
| Task 5: [checkers](results/development/evaluators/README.md) | None is good enough alone. The AI judge looked perfect on 17 answers, but not on 138 more |
| Task 5: [learned lesson](results/development/lesson/README.md) | The old mistake was repaired (3 of 3 instead of 1 of 3). On new questions it helped very little (18 instead of 17 of 21) |
| [Smaller budget](results/development/budget/README.md) | 6 calls instead of 20: 22% cheaper, but only 25 instead of 32 of 33 runs right |
| [Search](results/development/search/README.md) | Showing 10 judgments instead of 5 helped most. Re-ranking did not help |
| [A fix for C11](results/development/c11_fix/README.md) | C11 got better, C03 got worse, so we undid it |

### Run it again

The runs below use the paid AI. The four commands of the benchmark, from the assignment's guide:

```bash
cd VAIDH_Agentic_AI_Data_230/common
python check.py --output ../../baseline.json --agent python ../../baseline.py
python check.py --output ../../proposed.json --agent python ../../agent.py
python check.py --only C10 C12 --repeat 3 --output ../../base3.json --agent python ../../baseline.py
python check.py --only C10 C12 --repeat 3 --output ../../proposed3.json --agent python ../../agent.py
```

The experiments. Most of them skip a run whose result is already saved, so move its folder away first if you want to run it again:

| Command | What it runs |
|---|---|
| `python experiments/task1.py --folder results/new_task1` | Task 1. Name a new folder |
| `python experiments/task2.py run` | Task 2, memories and models |
| `python experiments/task3.py run` | Task 3, and the comparison of the two search texts (ablation) |
| `python experiments/task4.py run` | Task 4: parts of the story, with a program that is killed after saving. `table` shows the saved results |
| `python experiments/task5.py practice static`, then `exam`, `exam2` | Task 5, rules. Our own test tasks are in `experiments/stress` and `experiments/stress2` |
| `python experiments/evaluators.py run`, then `others` | Task 5, checkers |
| `python experiments/lesson.py learn`, then `test` | Task 5, lesson |
| `python experiments/budget.py` | the smaller budget |
| `python experiments/search.py score` | search, without paid AI |
| `python experiments/results_table.py` | builds `results.csv` from the saved runs, without AI |

## Model, settings and cost

- **AI:** OpenAI `gpt-6-luna`, low reasoning effort, at most 20 AI calls and 40 tool calls for a task. `gpt-5.6-luna` only in the comparison of models.
- **Search:** `BAAI/bge-m3` on the CPU, with the supplied vectors.
- **Cost:** calculated from the measured tokens with the prices read on 23 December 2026: $0.125 (input) and $0.50 (output) per million tokens.
  The input price is the highest one that can apply, so the real cost may be lower. A question on the page costs less than one cent in most cases.
- **All development and all experiments together:** $1.43. The 36 final runs are $0.042 of it.
- The final runs were made with commit `4d1fc4b`. After that, the files were only sorted into folders.
- Libraries: OpenAI, LangGraph, Streamlit, sentence-transformers, NumPy, pytest. Versions are in `requirements.txt`.

## Known limits

- **C11 is not solved.** It allows only 3 AI calls. The assistant often reads "only if approved" as "nothing to do" and prepares no message.
- The rules were improved with the same 12 benchmark cases, so 11 of 12 says little about new tasks. The exam tasks in Task 5 are new ones.
- The comparisons of Tasks 1 to 5 were made before the last fix of the final answer ([details](results/development/page/README.md)).
- Our labels, checklists and exam tasks were written with AI help. No lawyer has checked them.
- The reviewer can make a right result worse: in C03 it once turned the saved name "Priya" into a sentence.
- The AI does not always decide the same way. The code guarantees only the access checks, the approvals and that nothing is saved twice.
- There is no login. On this practice page you choose who you are.

## AI assistance

| What | AI used |
|---|---|
| The assistant itself: answers, reviewer, helpers, lessons, AI judge | OpenAI `gpt-6-luna`. `gpt-5.6-luna` only to compare two models in Task 2 |
| Search in the judgments | `BAAI/bge-m3`, a free model that runs on the own computer |
| Coding agent for building the project | Claude Code |

The code, the experiments, the test tasks, the labels and the README files were written with an AI coding assistant (Claude Code). I decided the
direction step by step, questioned the results and approved each part. Some of these decisions started as a suggestion of the AI assistant. I discussed
them first and then chose them. The handwritten report and the video are my own work.

**My decisions about the design**

- Replace the plan at the start with a draft, a reviewer, and separate helpers only for what is missing.
- A person must approve every lesson before the assistant uses it, like a reminder.
- Proactive instead of adaptive for new documents: it cost about the same, was simpler, and missed nothing.
- Remove the re-ranker and the keyword search, because they made the project more complex and did not help.
- Tell the last AI call about the list of tools used, also in its instructions, and not only give it the list.
- Start again with small, simple steps when the first version of the code was too complex to understand, and leave out FastAPI.

**My decisions about the testing**

- Test every change of the rules on all 12 cases, not on 5 chosen ones.
- Check all 138 other answers instead of a random sample, because a sample can be lucky.
- Add a second, harder exam with four more tasks, after asking if two tasks are enough.
- Test the fix for C11 also on the other cases and on the page, and undo it if something gets worse. It did, so we undid it.
