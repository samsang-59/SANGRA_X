# Brainstorm: Coding Debug Agent

Date: 25 December 2026 (updated 28 December 2026)

## 1. What we are building

A **multi-agent system** that takes your code and a bug description, finds the bug, fixes it, and asks a human for approval along the way.

| Question | Answer |
|---|---|
| **Why** | Curiosity about how coding agents like Claude Code or Codex work, by building a small one |
| **For whom** | Tech people |
| **Scope** | Debugging only. No other coding tasks |
| **Design approach** | From scratch, without reusing any earlier design |

## 2. Input and supported code

- **Code from:** a local folder or a GitHub link
- **Plus:** a description of the bug
- **Language:** Java only
- **Project type:** Maven only. DSA programs must be placed inside a Maven layout
- **Not supported for now:** single file, Gradle, other languages. A folder is uploaded as one ZIP (see `CN_Design.md`)

**Maven** is a tool that builds a Java project and runs its tests with one command (`mvn test`).

**Why Java:** the developer is comfortable with it and with DSA, and so can judge whether the agent found and fixed the bug correctly.

## 3. Where you use it

- **Web app** and **terminal**, both using one backend and one agent
- You **sign up and log in** to use it
- Designed for **many users**

## 4. The core idea: prove the bug, then fix it

1. The agent searches the code for **where** the bug may be.
2. It writes a **bug test** to prove **that** the bug exists.
3. The test should **fail** on the old code.
4. After the fix, the same test should **pass**.
5. The other tests should still pass, showing nothing else broke.

**Example:** the bug is "login succeeds with a wrong password". The bug test says a wrong password must be refused. It fails before the fix and passes after it.

## 5. Full app flow

| Step | What happens |
|---|---|
| 0 | Sign up or log in (terminal or web) |
| 1 | Give a folder or GitHub link + bug description |
| 2 | The run joins the queue |
| 3 | It gets a slot and the agent searches (live steps) |
| 4 | The agent writes a bug test. **You approve or reject** |
| 5 | The test runs on the old code. **Fails:** continue. **Passes:** the agent asks for more details |
| 6 | The agent writes a fix |
| 7 | All tests run, plus your custom test if you add one |
| 8 | One screen with the change and the results. **You approve**, reject, or edit the fix |
| 9 | Delivery |
| 10 | Download the run record, then finish the session, or press **Still not fixed** |

## 6. Human approval rules

| Situation | What you can do |
|---|---|
| Bug test is wrong | Say why (up to 3 times), or write your own test |
| Test does not compile | Rewritten up to 3 times, then the run stops |
| Test crashes or fails unclearly | The judge gives its view, **you always decide** |
| Test passes on old code | Give more details, up to 3 tries, then the run stops |
| Fix is wrong | Say why (up to 3 times), or edit the fix yourself. All tests then run on your version |
| Something breaks after the fix | See the report, then accept anyway, try again (up to 3), or reject |
| You have a doubt at the end | Add a custom test (optional) |

## 7. Delivery

| Source | How you get the result |
|---|---|
| **Folder (web)** | You download the changed files and apply them yourself |
| **Folder (terminal)** | Changes are applied only if you say yes. If you edited a file the fix changes, nothing is applied; fixed files are saved as `.fixed` |
| **GitHub link** | You choose: download, view on screen, or pull request |

The agent uses Git only for a pull request.

## 8. Queue, slots and limits

| Rule | Decision |
|---|---|
| **Queue limit** | 50, counting working and waiting-in-line runs |
| **Paused runs** | Not counted in the 50 |
| **Per user** | One active run. A paused run counts as active |
| **Waiting for your reply** | Progress is saved and the slot is freed |
| **Reply within 4 hours** | The run rejoins the queue, or waits if it is full |
| **No reply for 4 hours** | The run is rejected and the server's code copy is deleted |
| **Approved runs** | The expiry clock stops; no need to approve again |
| **AI calls** | 30 per run (for now), one shared pool. Searcher max 15; fixer max 5 reads per attempt |

**Why free the slot:** with 5 slots, if 1 run waits for approval, only 4 slots are in use, so the next run can start.

## 9. While a run is working

- You see **live steps**, such as "Reading LoginService.java".
- If you close the browser or lose internet, the run **keeps working**. Saved steps are shown when you return.
- You can **cancel** at any time before delivery. The agent stops, the slot is freed and the server's copy is deleted. A new run takes a fresh copy.
- The agent works on a **copy**. The server never touches your files.
- Every reply shows the run ID, **status** and current step.

## 10. Running tests safely

- Tests run in a **separate container** (a sealed box), not directly on the server.
- **Internet is on only to download libraries**, and **off while tests run**, so hidden code cannot send your data out.
- No project code should run while the internet is on.

**Safeguards (values in `OS_Design.md`):**

- A **test timeout**, to kill endless loops
- **CPU and memory limits** on the container
- A **new container for each run**

## 11. After a run

- **No history.**
- **Still not fixed:** if the bug remains, the same run restarts with a new bug test. Retry counts restart from 0; only the remaining AI calls are used.
- You can download the **time, bug description, test, fix and report**.
- Press **Finish session**, or it ends automatically after 4 hours (counted from delivery). The record is then deleted.
- **New bug while that session is open:** you are warned, then the old run is closed and the new one starts with a fresh 30 calls.

## 12. Build order

**Method:** design the whole backend first. Then build one feature at a time: its **backend**, then its **screen**, then **debugging**.

### Stage 1: the core fix flow

| # | Feature | What is included |
|---|---|---|
| 1 | Submit a bug | Folder upload + bug description, Maven Java check, working copy |
| 2 | Agent search | Find suspicious code, live steps, keeps working on disconnect, AI call limit |
| 3 | Bug test | Write the test, approve or reject, run in a container, ask for details |
| 4 | Fix | Propose, approve or reject or edit, run all tests, custom test |
| 5 | Report and deliver | Accept / retry / reject, download changes, still not fixed, download record, finish session |

### Stage 2: many users

| # | Feature | What is included |
|---|---|---|
| 6 | Sign up and login | Accounts, signed token, ownership checks, one active run per user |
| 7 | Queue | Slots, limit of 50 |
| 8 | Pause, resume and cancel | Saved progress, 4-hour expiry, deleting code copies |

### Stage 3: more ways in and out

| # | Feature | What is included |
|---|---|---|
| 9 | GitHub link | Download or view the result |
| 10 | Terminal client | Same backend |
| 11 | Pull request | Built last |

In stage 1 a run simply waits for your approval. Freeing slots and expiry come in feature 8. The design includes users from the start, even though login is built in feature 6.

## 13. Design order

1. Brainstorming (**done**)
2. AI layer (**done**, see `AI_Layer.md`)
3. Backend architecture (**done**, see `Backend_Architecture.md`)
4. OS and CN design (**done**, see `OS_Design.md` and `CN_Design.md`)
5. Tech stack (**done**, see `Tech_Stack.md`)
6. Database design (**done**, see `Database_Design.md`)
7. Feature-by-feature build, with debugging after each (**next**, see `Roadmap.md`)
8. Frontend screens are built with their features

## 14. Open items

| Item | Settle in |
|---|---|
| Final number of AI calls per run (30 for now) | Testing |
