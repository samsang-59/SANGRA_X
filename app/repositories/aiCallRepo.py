"""SQL for the ai_calls table. One row = one call that counts towards the limit."""
from app import db


async def count_calls(run_id: int, role: str | None = None) -> int:
    """All calls of the run, or only one role's calls."""
    async with db.pool.acquire() as conn:
        return await conn.fetchval(
            "SELECT count(*) FROM ai_calls WHERE run_id = $1 AND ($2::text IS NULL OR role = $2)",
            run_id, role)


async def add_call(run_id: int, role: str, provider: str, model: str) -> None:
    async with db.pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO ai_calls (run_id, role, provider, model) VALUES ($1, $2, $3, $4)",
            run_id, role, provider, model)
