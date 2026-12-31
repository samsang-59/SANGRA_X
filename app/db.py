import asyncpg

from app import config

# A pool keeps a few database connections open and lends them out.
pool: asyncpg.Pool | None = None


async def connect(url: str | None = None) -> None:
    global pool
    pool = await asyncpg.create_pool(url or config.DATABASE_URL, min_size=1, max_size=10)


async def close() -> None:
    if pool:
        await pool.close()
