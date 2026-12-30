# Backend Architecture

## 1. Layers

![Backend layers](be_layers.png)

| Layer | Job |
|---|---|
| Router | Sends the request to the right place |
| Auth middleware | Checks the signed token: who are you? |
| Validator | Checks the shape of the request. No database |
| Controller | Turns the service's result into a reply |
| Service (code director) | Decides the next step, calls agents, checks ownership. Returns results only |
| Repository | All SQL and transactions |

The AI agents are separate modules that the service calls.

## 2. Accounts and security

- **Registration:** create an account. Password stored hashed, never as plain text.
- **Authentication:** password at login, then a signed token (JWT) on every request. No database read to check it.
- **Token expiry:** 4 hours. Web keeps it in an `HttpOnly` cookie, the terminal sends it in a header. `POST /logout` clears the cookie; a stolen copy works until it expires.
- **Login protection:** limits on failed tries (see `CN_Design.md`).
- **Authorization:** every run request (view, approve, cancel, download) is checked with `run id + user id`. Another user's run gives **404**.
- The user ID always comes from the token, never from the request.

![Request checks](be_auth.png)

## 3. Requests run in the background

The controller replies at once with `runId`, `status` and `step`. The work continues in the background.

![Run status](be_status.png)

**Final approval** marks the run `successful` at once, without rejoining the queue (no AI calls or test runs are left).

**New bug while a successful session is open:** you are warned first. If you continue, the old run is closed (its server folder is deleted) and the new run starts with a fresh 30 AI calls. A run that is queued, working or waiting for you blocks a new one.

**Endpoints** (a separate one for each action)

| Request | Purpose |
|---|---|
| `POST /signup`, `POST /login` | Account and token |
| `POST /runs` | Submit code and bug description |
| `GET /runs/{id}` | Status and step |
| `POST /runs/{id}/approve` | Approve a test or a fix |
| `POST /runs/{id}/reject` | Reject, with the reason |
| `POST /runs/{id}/details` | Give more details about the bug |
| `POST /runs/{id}/own-test` | Use your own test |
| `POST /runs/{id}/continue` | After the judge: it is my bug, with an optional note |
| `POST /runs/{id}/edit-fix` | Send your own fix |
| `POST /runs/{id}/cancel` | Cancel |
| `POST /runs/{id}/not-fixed` | Still not fixed |
| `GET /runs/{id}/download` | Changed files and record |
| `POST /runs/{id}/finish` | Finish session |
| `GET /runs/{id}/events` | Live steps (SSE) |
| `POST /runs/{id}/retry` | Retry after the AI service failed |
| `POST /logout` | Clear the login cookie |

## 4. What is stored where

| Data | Place |
|---|---|
| Users | Database |
| Status, step, owner | Database |
| Bug description, baseline results, searcher report, bug test | Database |
| AI calls used, retry counts, waiting start time | Database |
| Waiting line (status `queued`, ordered by join time) | Database |
| Project copy: `clean/` and `attempt-N/` | Disk, path saved in database |
| File list for the searcher | Memory (code can rebuild it) |

Progress is saved after **every step**.

## 5. Safety rules

| Problem | Rule |
|---|---|
| Two Approve clicks (race condition) | Row lock: `SELECT ... FOR UPDATE`, then check status `waiting` and the wait reason (see `Database_Design.md`). Otherwise reject (409) |
| Two workers pick one queued run | Same conditional update |
| Cancel while working | Check status before every step and AI call; stop the test container |
| Server restart | Continue `running` runs from the step after the last completed one |
| Run keeps crashing the server | Mark `failed` after 2 restarts |
| AI calls lost in a crash | Count each call as it happens |
| Project folder missing on resume | Check it exists before continuing; if not, mark `failed` with the reason |

## 6. Fixing safely

![Fix attempts](be_fix.png)

A database transaction cannot undo file writes, so the fixer writes into a copy and one transaction switches to it.

**Test container:** a time limit for each test run, CPU and memory limits (values in `OS_Design.md`), and a new container for every run.

## 7. Delivery and cleanup

| Source | Result |
|---|---|
| Web + folder | Download the changed files and apply them yourself. Old and new lines are shown |
| Terminal | Shows changes, applies only if you say yes. If you edited any file the fix changes, nothing is applied: all fixed files are saved as `.fixed` and you merge them |
| GitHub link | Download, view or pull request |

The project folder is deleted on **Finish session**, **4 hours after delivery**, **cancel** or **expiry**.

**Still not fixed** (available until the folder is deleted): restarts at P6 with a new test (yours or the test writer's), runs it on the fixed code, keeps the first bug test, and uses the remaining AI calls. Retry counts restart from 0. The server works on its own copy, so tell the agent what is wrong.
