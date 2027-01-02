"""All SQL lives here. YOU WRITE THIS FILE (Task 1).

How asyncpg works, with a users example:

    async with db.pool.acquire() as conn:          # borrow a connection
        row = await conn.fetchrow(                 # one row, or None
            "SELECT id, email FROM users WHERE id = $1", user_id)
        new_id = await conn.fetchval(              # one single value
            "INSERT INTO users (email, password_hash) VALUES ($1, $2) RETURNING id",
            email, password_hash)
        await conn.execute("DELETE FROM users WHERE id = $1", new_id)

        async with conn.transaction():             # all or nothing
            ...

$1, $2 are placeholders. Never build SQL with f-strings (SQL injection).
"""
import json
from pathlib import Path

import asyncpg

from app import db


async def get_open_run(user_id: int) -> dict | None:
    """Return {"id", "status", "code_path"} of this user's run, or None if there is none."""
    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, status, code_path FROM runs WHERE user_id = $1", user_id)
    return dict(row) if row else None


async def create_run(user_id: int, bug_description: str, runs_dir: Path,
                     replace_run_id: int | None = None) -> int | None:
    """Insert a new run and return its id, or None if the user already has one."""
    try:
        async with db.pool.acquire() as conn:
            async with conn.transaction():
                if replace_run_id is not None:
                    await conn.execute(
                        "DELETE FROM runs WHERE id = $1 AND user_id = $2",
                        replace_run_id, user_id)
                run_id = await conn.fetchval(
                    """INSERT INTO runs (user_id, status, queued_at, bug_description, code_path)
                       VALUES ($1, 'queued', now(), $2, '')
                       RETURNING id""",
                    user_id, bug_description)
                await conn.execute(
                    "UPDATE runs SET code_path = $1 WHERE id = $2",
                    str(runs_dir / str(run_id)), run_id)
        return run_id
    except asyncpg.UniqueViolationError:
        return None


async def delete_run(run_id: int) -> None:
    """Delete one run. Used to undo if moving the files fails."""
    async with db.pool.acquire() as conn:
        await conn.execute("DELETE FROM runs WHERE id = $1", run_id)


async def add_search(run_id: int, location: dict) -> None:
    """Append one found place to the run's search_list. The last one is the current one."""
    async with db.pool.acquire() as conn:
        await conn.execute(
            "UPDATE runs SET search_list = search_list || $2::jsonb WHERE id = $1",
            run_id, json.dumps([location]))


async def delete_waiting_run(run_id: int, user_id: int) -> str | None:
    """Delete this user's run only if it is waiting. Returns its folder, else None.

    One statement checks and deletes, so the status cannot change in between.
    """
    async with db.pool.acquire() as conn:
        return await conn.fetchval(
            """DELETE FROM runs WHERE id = $1 AND user_id = $2 AND status = 'waiting'
               RETURNING code_path""",
            run_id, user_id)


async def requeue_run(run_id: int, user_id: int) -> bool:
    """waiting (for a problem outside the project) -> queued, for this user's run only.

    One statement checks and changes, so of two Retry presses only one wins.
    """
    async with db.pool.acquire() as conn:
        result = await conn.execute(
            """UPDATE runs SET status = 'queued', wait_reason = NULL,
                   waiting_since = NULL, expires_at = NULL
               WHERE id = $1 AND user_id = $2
                 AND status = 'waiting' AND wait_reason IN ('ai_unavailable', 'setup_failed')""",
            run_id, user_id)
    return result == "UPDATE 1"


async def start_run(run_id: int) -> dict | None:
    """queued -> running. Returns the job, or None if not queued."""
    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE runs SET status = 'running' WHERE id = $1 AND status = 'queued'
               RETURNING bug_description, code_path, restart_count""",
            run_id)
    return dict(row) if row else None


async def end_run(run_id: int, status: str, wait_reason: str | None = None) -> None:
    """running -> waiting / successful / failed. A waiting run expires after 4 hours."""
    async with db.pool.acquire() as conn:
        await conn.execute(
            """UPDATE runs SET status = $2, wait_reason = $3,
                   waiting_since = CASE WHEN $2 = 'waiting' THEN now() END,
                   expires_at = CASE WHEN $2 = 'waiting' THEN now() + interval '4 hours' END
               WHERE id = $1 AND status = 'running'""",
            run_id, status, wait_reason)


async def get_baseline(run_id: int) -> dict | None:
    async with db.pool.acquire() as conn:
        text = await conn.fetchval("SELECT baseline_result FROM runs WHERE id = $1", run_id)
    return json.loads(text) if text else None


async def save_baseline(run_id: int, result: dict) -> None:
    async with db.pool.acquire() as conn:
        await conn.execute(
            "UPDATE runs SET baseline_result = $2::jsonb WHERE id = $1",
            run_id, json.dumps(result))


async def get_search_memory(run_id: int) -> dict:
    async with db.pool.acquire() as conn:
        text = await conn.fetchval("SELECT search_memory FROM runs WHERE id = $1", run_id)
    return json.loads(text) if text else {}


async def save_search_memory(run_id: int, memory: dict) -> None:
    async with db.pool.acquire() as conn:
        await conn.execute(
            "UPDATE runs SET search_memory = $2::jsonb WHERE id = $1",
            run_id, json.dumps(memory))


async def recover_runs(max_restarts: int) -> tuple[list[int], list[int]]:
    """At server start, nothing is really running.

    A 'running' run goes back to 'queued', or to 'failed' after too many restarts.
    Returns (ids to start, ids that just failed).
    """
    async with db.pool.acquire() as conn:
        async with conn.transaction():
            rows = await conn.fetch(
                """UPDATE runs SET
                       status = CASE WHEN restart_count >= $1 THEN 'failed' ELSE 'queued' END,
                       restart_count = restart_count + 1
                   WHERE status = 'running'
                   RETURNING id, status""",
                max_restarts)
            queued = await conn.fetch(
                "SELECT id FROM runs WHERE status = 'queued' ORDER BY queued_at")
    return ([r["id"] for r in queued], [r["id"] for r in rows if r["status"] == "failed"])


async def get_run(run_id: int, user_id: int) -> dict | None:
    """{"status", "wait_reason"} of this user's run, or None."""
    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT status, wait_reason FROM runs WHERE id = $1 AND user_id = $2",
            run_id, user_id)
    return dict(row) if row else None
