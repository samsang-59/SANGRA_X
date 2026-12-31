# SANGRA_X: a multi-agent coding debugger

Give it a Java Maven project and a description of a bug. It locates the suspicious code, **writes a test that proves the bug**, proposes a fix, runs the tests, and **asks a human to approve** before anything is delivered.

Built to understand how coding agents such as Claude Code and Codex work, by designing and building a small one from first principles.

> **Status:** system design complete. The backend of Feature 1 (submit a bug) is built and tested; the AI agents and the screens are not built yet (see the [roadmap](docs/Roadmap.md)). To run what exists, see [SETUP](SETUP.md).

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

Python, FastAPI, PostgreSQL (raw SQL with asyncpg), Docker, and LLM APIs (Gemini, then Groq, then OpenRouter as fallbacks).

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
