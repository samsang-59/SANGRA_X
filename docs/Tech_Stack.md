# Tech Stack

| Part | Choice | Why |
|---|---|---|
| Backend language | Python | To learn it for AI engineering work |
| Framework | FastAPI | Async, request checks with Pydantic, streaming for SSE |
| Database | PostgreSQL | Linked data, strict rules, transactions, row locking |
| Flexible data | `JSONB` columns | Searcher report, test results, without a second database |
| Database access | Raw SQL with `asyncpg` | To practise DBMS and see what runs |
| Queue | A PostgreSQL table | No extra tool such as Redis needed at this size |
| Test containers | Docker | Widely used, ready images for Java and Maven |
| AI | Free tier: Gemini, then Groq, then OpenRouter | No cost for now. Paid can be decided later |

**Still open:** web frontend and terminal client tools (picked when we build those features), exact model names.

## Design needs in Python

| Need | Tool |
|---|---|
| Many runs waiting at once | `async` / `await` |
| 3 test slots | `asyncio.Semaphore(3)`, released with `try / finally` |
| `startNext()` | `asyncio.Lock()` |

**Watch out:** a slow, non-async call inside an `async` function freezes **all** runs.

## Raw SQL rule

User input is never joined into the query text. It is passed as a parameter (`$1`), which prevents SQL injection. All SQL stays in the repository layer.

## AI provider fallback

```
AI call -> Gemini -> Groq -> OpenRouter -> pause the run
```

- One function makes all AI calls. Only it knows about providers.
- **Per-minute limit** (429): wait and retry the same provider.
- **Daily limit** (429): switch to the next provider.
- **No reply** after the timeout and retries: switch to the next provider.
- The switch happens **at once, even in the middle of a run**. The run's information is in our database and is sent with every call.
- Tests and your approval still check every fix, whichever model wrote it.
- The provider and model of **each call** are recorded.

**Costs of this choice**

- Three accounts and API keys, and a small and a strong model at each.
- Models behave differently: run the evaluation set on **each** provider.
- Users' code can go to three companies, so the screen must say so. Gemini's free tier may use prompts to improve Google's products. Use practice code only.
- Free limits are low: expect only 1 or 2 runs at a time, though the design allows 15.

## To check during the build

- Each provider's current free limits, on its own pages.
- Decided: a call rejected with 429 does not count towards the 30 AI calls (see Database_Design.md).
- Worst case when nothing replies: 3 x 254 sec, about 13 min, and up to 12 of the 30 calls.
