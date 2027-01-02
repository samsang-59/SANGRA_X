# SANGRA_X: a multi-agent coding debugger

Give it a Java Maven project and a description of a bug. It locates the suspicious code, **writes a test that proves the bug**, proposes a fix, runs the tests, and **asks a human to approve** before anything is delivered.

Built to understand how coding agents such as Claude Code and Codex work, by designing and building a small one from first principles.

> **Status:** system design complete. Features 1 (submit a bug) and 2 (agent search) are built, with their screen: upload a project and watch the searcher agent find the bug, live. Writing the bug test and the fix are not built yet (see the [roadmap](docs/Roadmap.md)). To run what exists, see [SETUP](SETUP.md).

## How it works

1. **Search:** a searcher agent finds where the bug may be.
2. **Prove:** a test-writer agent writes a test that should fail on the old code.
3. **Judge:** if the result is unclear, a judge agent gives its view and the human decides.
4. **Fix:** a fixer agent changes a copy of the code.
5. **Verify:** the bug test and the existing tests run in an isolated container.
6. **Approve and deliver:** the human reviews the change and results, then downloads it.

A **code director** (plain code, not an LLM) controls the order of steps, checks every agent reply and enforces the limits.

![AI layer architecture](docs/architecture.png)

## Design highlights

| Concern | Decision |
|---|---|
| Proof before fix | A bug test must reproduce the problem before any fix is written |
| Human in the loop | The bug test and the fix both need approval |
| Cost control | At most 30 AI calls per run, with provider fallback |
| Safety | Project code runs in a container with limits, with no internet during tests |
| Concurrency | Limited run and test slots, row locks, unique constraints |
| Recovery | Progress is saved after each step, so a run can continue after a restart |
| Live updates | Server-Sent Events, resumable after a disconnect |
| Privacy | Code is sent to the AI providers used; runs are not kept as history |

## Tech stack

Python, FastAPI, PostgreSQL (raw SQL with asyncpg), Docker, and LLM APIs (Gemini, then Groq, then OpenRouter as fallbacks). The screen is React with Vite.

## Built so far: Feature 1, submit a bug

Upload a zipped Java Maven project with a bug description. It is checked, saved and queued.

```
React screen -> router -> validators -> controller -> service -> repository -> PostgreSQL
                                       unexpected failure -> central error handler
```

The service returns result codes only; the controller turns them into HTTP replies. All SQL and transactions live in the repository.

### `POST /runs`

Fields: `project` (ZIP), `bug_description`, `confirm_replace` (default `false`).

| Reply | When |
|---|---|
| `201` with `runId` | Run saved as `queued` |
| `400` | Empty or over 5,000-character description, unreadable ZIP, unsafe paths or links, no `pom.xml` |
| `409` | A run is already active, or a finished run needs confirmation to be replaced |
| `413` | ZIP over 20 MB, or over 200 MB or 5,000 files when unzipped |
| `503` | The database is unreachable |

### Design decisions

| Problem | Decision | Reason |
|---|---|---|
| Two clicks at the same moment | `UNIQUE (user_id)` on `runs` | Both can pass an "is there a run?" check; the database still allows one row |
| Replacing a finished run | Delete the old row and insert the new one in one transaction | If the insert fails, the old row comes back |
| A new run while one is queued, running or waiting | Refused | A waiting run should be answered or cancelled, not overwritten |
| When to delete the old folder | Only after the new run is saved | A rejected upload leaves the old result untouched |
| File names such as `../../x` | Work out where each entry would land; reject if outside | Stops files being written over the server or other users' runs |
| ZIP bombs | Check file count and total size from the ZIP's list, before writing | The disk is never filled |
| Project layout | `pom.xml` at the top, or inside one single folder | Covers both common ways of zipping, without guessing between projects |
| Moving the files fails | Remove the new folder and row | A leftover `queued` row would block the user |
| Database down | One central handler returns `503` | No repeated `try/except`; details go to the log, not to the user |

### Tests

`pytest` runs against a real PostgreSQL test database (108 tests). For Feature 1:

| Area | Covered |
|---|---|
| Repository (5) | Create, read, refuse a second run, replace, delete |
| Upload (13) | Good project, single top folder, not Maven, not a ZIP, path traversal, symlink, too many files, too big, empty description, active run, replace a finished run, read-only folder, database down |

### Debugging notes

- **Tried by hand:** double submit, a non-Maven ZIP, replacing a finished run, stopping and restarting the database.
- **Bug found:** replacing a run left the old folder behind. OneDrive had marked it read-only, and `ignore_errors=True` hid the failure. The tests had not caught it because they used a folder outside OneDrive. Fixed by clearing the flag, logging anything that still cannot be deleted, and adding a test.

## Feature 2, agent search

One function that every agent uses to call an LLM, the searcher agent, and live steps on the screen.

| Situation | What it does |
|---|---|
| `429` (too many requests) | 2 retries, then the next provider. Not counted |
| Timeout (60 seconds), server error, cannot connect | 1 retry between them, then the next provider. Timeouts and server errors are counted |
| Daily limit, wrong key or model | Next provider at once |
| No provider answers | `ai_unavailable` |
| 30 calls used in the run | `call_limit` |
| Searcher has used 15 | `searcher_limit`, so the user can be asked where the bug is. Other agents can still call |

The waits between retries grow and include a random part, so runs do not retry together. The limits are checked before every attempt. A provider that was given up on is skipped for 5 minutes.

These rules are tested with fake providers, so testing uses no quota. `python -m scripts.ping_ai` makes one real call to each provider.

### The searcher agent

It finds the file, function and line that cause the bug. The AI only sends text, so the code offers it three tools: list, search and read. Each call carries the whole story so far, because the model remembers nothing.

| Problem | Decision |
|---|---|
| A path such as `../../.env` | Work out where it leads; refuse anything outside the run's own folder |
| Passwords in config files | The AI sees only `.java` files and `pom.xml` |
| A file or function that does not exist | Say what is wrong and ask again |
| An answer about code it never read | Refused until the whole function has been read |
| Endless wrong replies or repeats | At most 2 retries in a row, and 15 calls in total |

### Running in the background

`POST /runs` replies as soon as the run is saved. The code director, which is plain code, then moves it `queued` → `running`, saves every step, and leaves it `successful`, `waiting` or `failed`.

The searcher saves its notes after every AI call. If the server stops mid-run, the next start continues from those notes instead of paying for the same calls again. After 2 restarts the run is marked `failed`, so one bad run cannot crash the server for ever. This assumes a single server.

### Live steps

`GET /runs/{id}/events` streams the steps with Server-Sent Events. It first sends the saved steps, then new ones as they happen, then an `end` event with the final status. Each step carries its number, so a reconnect asks only for what it missed. A ping goes out after 20 quiet seconds.

Connections do not poll the database in a loop. The server keeps a note of who is watching which run, and the director wakes those connections when it saves a step. The note lives in memory, so this assumes a single server.

### The screen

It asks `GET /runs/current` when it opens. One user has at most one run, so nothing needs to be stored in the browser, and a refresh or another device finds the same run. It then shows the saved steps and follows the new ones. If the server restarts, it reconnects and asks only for what it missed.

Debugging by hand: stopping the server mid-search showed that the screen froze without saying so. The development proxy kept the browser's connection open after the server died. It now closes it, so the screen says it is reconnecting and carries on by itself.

### Retry after the AI was unreachable

`POST /runs/{id}/retry` puts the run back to `queued`, and the searcher continues from its saved notes. Calls already used still count. It works only on your own run while it waits for the AI. One SQL statement checks and changes the status, so two presses start it once.

The server does not check the providers first. Listing a provider's models can succeed while a real call still fails, so the retry itself is the test.

### Cancel a waiting run

`POST /runs/{id}/cancel` deletes the run and its folder. It works only on your own run while it is waiting. The check and the delete are one SQL statement, so the status cannot change in between. A queued or running run gets `409`, a finished one gets `409`, and someone else's gets `404`. Stopping a run that is working comes later.

### Debugging notes

A test with a planted bug (an integer division two calls away from the symptom) used real models.

- **First run:** 13 of 15 calls were wasted. One model left its reply empty and put the JSON in its `reasoning` field, and a busy provider was retried at every step. After both fixes the same bug was found in 6 calls.
- **Then:** the searcher named a function it had only seen being called. It happened to be right. The "must have read it" rule came from this.

`python -m scripts.try_searcher` repeats the experiment.

Also tried by hand: stopping the server mid-search, closing the browser mid-search (the run carries on), and refusing all three providers with wrong keys (the run waits instead of failing). A wrong file or function name from the AI is covered by tests with a fake AI.

## Feature 3, bug test (in progress)

### Running unknown code safely

A user's tests are unknown code, so Maven runs only inside throw-away Docker containers.

| Container | Internet | It sees |
|---|---|---|
| Download libraries | On | Only `pom.xml` and one empty class of ours |
| Run tests | Off | A copy of the project and the downloaded libraries |

Each container gets 1 CPU core, 1 GB of memory and a timer, and is removed afterwards. Libraries are kept in a separate folder for each run, so one project cannot poison another's.

**Known limit:** a crafted `pom.xml` can make Maven load add-ons during the download, while the internet is on. Closing this means allowing only the official Maven repository, which is not built yet.

The first real run failed offline: Maven's test plugin skips downloading its test runner when no class name looks like a test. The download step's empty class is therefore named `SangraxWarmupTest`. Tests with a fake container could not have caught this.

`python -m scripts.try_maven project.zip` tries both containers by hand.

### The baseline

Before any AI call, a run downloads the libraries and runs the project's own tests. The results and the time taken are saved, so a restart or a retry does not repeat it.

| What happens | The run |
|---|---|
| Tests pass, some already fail, or there are none | Goes on. Old failures are noted, not fixed |
| The project does not compile, Maven cannot read it, or the tests are too slow or too big | Stops (`failed`), with the reason |
| The libraries cannot be transferred, or Docker is unavailable | Waits, with a Retry button |

No AI call is spent on a project that cannot run.

### Not built yet

Login (a temporary user is used), the test writer, judge and fixer agents, and adding details to a run that is waiting for them. See the [roadmap](docs/Roadmap.md).

## Design documents

| Document | What it covers |
|---|---|
| [Brainstorm](docs/Brainstorm.md) | Problem, scope, user flow and limits |
| [AI layer](docs/AI_Layer.md) | Agents, decision points and failure handling |
| [Backend architecture](docs/Backend_Architecture.md) | Layers, endpoints, authentication and safety rules |
| [Operating system design](docs/OS_Design.md) | Slots, queue, locks and resource limits |
| [Network design](docs/CN_Design.md) | Live updates, uploads, sessions, timeouts and retries |
| [Tech stack](docs/Tech_Stack.md) | Choices and reasons |
| [Database design](docs/Database_Design.md) | Schema, indexes, transactions and locking |
| [Roadmap](docs/Roadmap.md) | Feature-by-feature build plan |

## Author

Sangram Ganta, B.Tech Computer Science, IIIT Bhubaneswar.
