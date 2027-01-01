# AI Layer Design

Bug-fixing agent for Java Maven projects. This file records the AI layer decisions.

**Marks used:** `(to measure)` = the number will come from testing.

---

## 1. Architecture

![AI layer architecture](architecture.png)

---

## 2. Flow diagram

Shapes: box = code, rounded = AI agent, slanted box = you, diamond = decision, oval = stop or jump.

![Flow part 1, P1 to P9](flow_part1.png)

![Flow part 2, P10 to P15](flow_part2.png)

**Bug test still failing after 3 fixes (P12):** you choose to edit the fix yourself, or go back to the searcher (P4) because the location may be wrong. If you want neither, the run stops with a report. Searching again uses the remaining AI calls; the searcher is told which location already failed (a hint, not a ban), then the flow continues from P5 as usual.

---

**Bug test on old code (P8):**

- **Won't compile:** back to the test writer (max 3), then stop with a report.
- **Passes:** you give more details and it goes back to the searcher (max 3), then stop.
- **Crash or failed check:** the judge gives its view (P9) and **you always decide**.

| Your choice at P9 | Next |
|---|---|
| It is my bug | Find callers, then fixer (P10, P11) |
| The problem is at line X | Your note goes to the fixer |
| The test is wrong | Feedback to the test writer (P6) |
| I will use my own test | Run it on the old code (P8) |
| I will write the fix | Find callers, then run all tests (P10, P12) |

**Each fix attempt (P11)** is written into a new copy of the clean code. A new attempt is also sent the earlier change and why it failed.

**Delivery (P14):** web folder: download the changed files. Terminal: applied only if you say yes. GitHub: download, view or pull request.

**Still not fixed (P15):** restarts at P6. The new test (yours or the test writer's) runs at P8 on the **fixed** code. The first bug test is kept. Retry counts restart from 0, but only the remaining AI calls are used.

---

## 3. Rules that apply at any point

| Situation | What happens |
|---|---|
| AI reply is not valid JSON | Send back the mistakes and the required format (max 2 retries). Still bad: STOP with report |
| AI service does not reply (60 sec) or says 429 | 429: 2 retries. Timeout: 1 retry (it costs 60 seconds and a call). Waits grow each time, then the next provider (Gemini, Groq, OpenRouter). Daily limit: switch at once. All fail: the run pauses and you can retry later (see `Tech_Stack.md`) |
| Total AI call limit reached (30, to measure) | If a fix exists: edit it yourself, or STOP with report. Before a fix exists: STOP with report |
| Shared call pool | All agents, judge included, draw from the same 30. No fixed share per agent |
| Searcher cap | At most 15 of the 30 (to measure). Reached: the searcher stops and you are asked for the file and function, which go straight to the test writer. Borrowing more calls from the 30 may be added after testing |
| Fixer cap | At most 5 searches and reads per attempt, inside the 30. Then it must write the fix |
| Waiting for your reply | Progress is saved and the slot is freed. Reply within 4 hours, else the run expires |
| You press Cancel (before delivery) | Status is checked before every step and AI call. Run stops, test container stopped, slot freed, server copy deleted |
| You lose the connection | Run keeps working |

Every retry counts toward the total call limit.

---

## 4. What each agent receives

| Agent | Receives | Can do | Returns |
|---|---|---|---|
| Searcher | Bug description, file list | List, search, read | JSON: found, file, function, reason |
| Test writer | Bug description, file, function code, how to call it, why suspected | Read a file if needed | JSON with the test |
| Fixer | Bug description, function code, reason, approved test, test error, lines where the function is used | Search and read (max 5 per attempt) | JSON with source changes only |
| Judge | Bug description, test, result, searcher's reason (a guess to check), function code | Nothing | JSON: verdict, one-line reason |

**Other users of the function:** we only warn. We do not write new tests for them.
If an existing test covers them, the before/after comparison shows whether they broke.
If not, the screen says **"not tested"**.

---

## 5. Why these choices

| Decision | Reason |
|---|---|
| Code is the director | Fixed steps need no AI. Saves calls |
| Own director code, not LangGraph | Learn how the flow works inside, and keep one record of progress (our tables) |
| Separate agents | One clear job each, easier to trace and debug |
| Searcher must have read the function it names | An answer has to rest on code it saw, not on a guess from the function's name |
| JSON replies | Code can read them directly |
| Approvals | AI can be wrong, you stay in control |
| Baseline tests | Tells old failures apart from new ones |
| Fixer cannot edit tests | It could "pass" by weakening the test |
| Small and strong models | Harder jobs get the strong model, to control cost |

---

## 6. Testing the agent (during development)

**Evaluation set:** buggy programs where you already know the answer. Start with about 5.

A full run passes only if:

1. The agent's bug test passes,
2. no existing test newly fails, and
3. your own hidden tests pass (the agent never sees them).

Run the whole set again after changing any prompt or model.

---

## 7. Still to measure or confirm

- Total call limit (30 for now), searcher limit (15 for now), fixer read limit (5).
- Is the small model good enough for the searcher?
