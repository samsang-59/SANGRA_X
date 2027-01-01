"""All SQL for the steps table: what has happened in a run, in order."""
from app import db


async def add_step(run_id: int, message: str) -> None:
    """Save the next step of this run (numbered 1, 2, 3...)."""
    async with db.pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO steps (run_id, step_number, message)
               SELECT $1, COALESCE(MAX(step_number), 0) + 1, $2 FROM steps WHERE run_id = $1""",
            run_id, message)


async def get_steps(run_id: int) -> list[str]:
    async with db.pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT message FROM steps WHERE run_id = $1 ORDER BY step_number", run_id)
    return [row["message"] for row in rows]


async def get_steps_after(run_id: int, after: int) -> list[tuple[int, str]]:
    """(number, message) of every step newer than `after`."""
    async with db.pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT step_number, message FROM steps
               WHERE run_id = $1 AND step_number > $2 ORDER BY step_number""",
            run_id, after)
    return [(row["step_number"], row["message"]) for row in rows]
