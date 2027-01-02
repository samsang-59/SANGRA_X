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
                       ('test_approval','fix_approval','more_details','ai_unavailable','setup_failed')),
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
    search_list      JSONB NOT NULL DEFAULT '[]',
    search_memory    JSONB NOT NULL DEFAULT '{}'   -- the searcher's notes, to continue after a restart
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
