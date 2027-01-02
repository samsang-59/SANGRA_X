import os
from pathlib import Path

import pytest

from app import config, db
from app.sandbox import containers
from app.services import baselineService, directorService

TEST_URL = os.getenv("TEST_DATABASE_URL", "postgresql://agent:agent@localhost:5433/codeagent_test")
SCHEMA = Path(__file__).parent.parent / "db" / "01_schema.sql"


@pytest.fixture(autouse=True)
async def clean_database(tmp_path, monkeypatch):
    """Every test starts with empty tables, one user (id 1) and an empty runs folder."""
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path / "runs")
    config.RUNS_DIR.mkdir()
    # submitting must not start a real search (it would call the real AI)
    monkeypatch.setattr(directorService, "start", lambda run_id, opening=None: None)

    # and no test starts Docker: the baseline passes silently unless a test wants it
    async def baseline_passes(run_id, run_dir, say):
        return None

    async def nothing():
        pass

    monkeypatch.setattr(baselineService, "prepare", baseline_passes)
    monkeypatch.setattr(containers, "remove_leftovers", nothing)
    await db.connect(TEST_URL)
    async with db.pool.acquire() as conn:
        await conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        await conn.execute(SCHEMA.read_text())
        await conn.execute("INSERT INTO users (email, password_hash) VALUES ('t@t', 'x')")
    yield
    await db.close()
