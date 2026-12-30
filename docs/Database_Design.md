# Database Design

Database: PostgreSQL only. Raw SQL with asyncpg, always with parameters. All SQL and transactions live in the repository layer.

## 1. Tables in one view

```
users (1) ──── (0 or 1) runs (1) ──┬── (many) steps
                                   ├── (many) ai_calls
                                   ├── (many) tests
                                   └── (many) attempts

login_failures   (stands alone: the typed email may have no account)
```

| Table | Stores |
|---|---|
| users | who signed up |
| runs | one open bug-fixing session |
| steps | live progress messages |
| ai_calls | every AI call |
| tests | bug tests, from the agent or the user |
| attempts | each try of the fixer |
| login_failures | wrong login tries |

## 2. Schema

```sql
CREATE TABLE users (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email          TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL
);

CREATE TABLE runs (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id          BIGINT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    status           TEXT NOT NULL CHECK (status IN
                       ('queued','running','waiting','successful','failed')),
    wait_reason      TEXT CHECK (wait_reason IN
                       ('test_approval','fix_approval','more_details','ai_unavailable')),
    last_step_done   TEXT,
    fix_tries        INT NOT NULL DEFAULT 0,
    test_tries       INT NOT NULL DEFAULT 0,
    search_tries     INT NOT NULL DEFAULT 0,
    restart_count    INT NOT NULL DEFAULT 0,
    queued_at        TIMESTAMPTZ,
    waiting_since    TIMESTAMPTZ,
    expires_at       TIMESTAMPTZ,
    bug_description  TEXT NOT NULL,
    code_path        TEXT NOT NULL,
    baseline_result  JSONB,
    search_list      JSONB NOT NULL DEFAULT '[]'
);

CREATE TABLE steps (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id       BIGINT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    step_number  INT NOT NULL,
    message      TEXT NOT NULL,
    UNIQUE (run_id, step_number)
);

CREATE TABLE ai_calls (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id     BIGINT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    role       TEXT NOT NULL CHECK (role IN
                 ('searcher','test_writer','judge','fixer')),
    provider   TEXT NOT NULL,
    model      TEXT NOT NULL,
    called_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ai_calls_run ON ai_calls (run_id);

CREATE TABLE tests (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id           BIGINT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    test_code        TEXT NOT NULL,
    written_by       TEXT NOT NULL CHECK (written_by IN ('agent','user')),
    is_approved      BOOLEAN NOT NULL DEFAULT false,
    result_old_code  TEXT CHECK (result_old_code IN ('pass','fail')),
    error_message    TEXT,
    judge_opinion    TEXT,
    user_reply       TEXT
);
CREATE INDEX tests_run ON tests (run_id);

CREATE TABLE attempts (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id            BIGINT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    attempt_number    INT NOT NULL,
    code_diff         TEXT,
    reason            TEXT,
    result_after_fix  TEXT CHECK (result_after_fix IN ('pass','fail')),
    error_message     TEXT,
    all_tests_result  JSONB,
    decision          TEXT NOT NULL DEFAULT 'waiting'
                        CHECK (decision IN ('waiting','approved','rejected')),
    UNIQUE (run_id, attempt_number)
);

CREATE TABLE login_failures (
    id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email     TEXT NOT NULL,
    ip        INET NOT NULL,
    tried_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX login_email_ip_time ON login_failures (email, ip, tried_at);
CREATE INDEX login_ip_time ON login_failures (ip, tried_at);
```

## 3. Decisions and why

| Decision | Why |
|---|---|
| A call rejected with 429 gets no ai_calls row | It gives no answer and costs no money, so it does not use up the 30. Retries stay limited by the backoff rule |
| AI calls used = count of ai_calls rows | One source of truth. At most 30 rows per run |
| role column, not one counter per agent | Same reason. The code director checks the limits before each call |
| Result after fix lives in attempts | Each try keeps its own result, nothing is overwritten |
| Old code is not stored in the database | It stays in the clean copy; only the diff is saved |
| judge_opinion, user_reply in tests | The judge only judges the bug test, one opinion per test. A rewritten test is a new row, so nothing is overwritten |
| wait_reason in runs | Each kind of pause accepts only its own reply |
| fix_tries, test_tries, search_tries in runs | Tries in the current round; set to 0 after "Still not fixed". Add 1 in the same transaction that saves the try |
| restart_count in runs | At most 2 restarts, so a run that crashes the server cannot loop |
| search_list (JSONB list) in runs | Keeps every search (file, function, line, reason); the last is current, earlier ones are told to the searcher as failed. Read only per run, so no extra table |
| UNIQUE (user_id) on runs | One open run per user, even if two requests arrive together |
| ON DELETE CASCADE | No history: deleting a run removes its rows |
| login_failures has no foreign key | Attackers may try emails that have no account |
| Index (email, ip, tried_at) | Limit of 5 failures per email + IP in 15 minutes |
| Index (ip, tried_at) | Limit of 10 failures per IP in 15 minutes |

## 4. Deleting a run

Cascade removes database rows only. The backend must also delete the code folder.

| When | What happens |
|---|---|
| Finish | delete folder and run row |
| 4 hours pass | delete folder and run row |
| Cancel | delete folder and run row |
| New bug while a successful or failed session is open | warn, delete old run, insert new one |
| Failed | keep until Finish or 4 hours, so the report can be downloaded |

For a new bug, delete the old row and insert the new one in one transaction.

### Background cleanup task

One async task inside the server wakes every 15 minutes, so no user request waits for cleanup.

1. `DELETE FROM login_failures WHERE tried_at < now() - interval '15 minutes'`
2. For runs where `expires_at < now()`: delete the code folder, then the run row.

Cleanup can be up to 15 minutes late, so every reply must also check `expires_at` itself.

## 5. Transactions and locking

**All-or-nothing writes.** When an attempt finishes: insert attempt, insert step, update run status. Call the AI and run tests first, then open a short transaction only to save.

**Approve button (row lock).**

1. `SELECT status, wait_reason, expires_at FROM runs WHERE id = $1 AND user_id = $2 FOR UPDATE`
2. If status is not `waiting`, wait_reason is not `fix_approval`, or `expires_at` has passed, reject.
3. Set the attempt's decision to `approved`, the run's status to `successful`, and wait_reason to NULL.
4. Commit, then deliver.

A conditional update (`UPDATE ... WHERE status = 'waiting' AND wait_reason = 'fix_approval'`) is also safe. Row lock was chosen.

## 6. Not needed

- Isolation level: the default, Read Committed, is enough.
- Caching: queries are small.
- Replicas, partitioning, sharding: one server, little data kept.
