import os
from pathlib import Path

import pytest

from app import config, db

TEST_URL = os.getenv("TEST_DATABASE_URL", "postgresql://agent:agent@localhost:5433/codeagent_test")
SCHEMA = Path(__file__).parent.parent / "db" / "01_schema.sql"


@pytest.fixture(autouse=True)
async def clean_database(tmp_path, monkeypatch):
    """Every test starts with empty tables, one user (id 1) and an empty runs folder."""
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path / "runs")
    config.RUNS_DIR.mkdir()
    await db.connect(TEST_URL)
    async with db.pool.acquire() as conn:
        await conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        await conn.execute(SCHEMA.read_text())
        await conn.execute("INSERT INTO users (email, password_hash) VALUES ('t@t', 'x')")
    yield
    await db.close()
