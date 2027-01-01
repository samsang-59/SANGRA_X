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
