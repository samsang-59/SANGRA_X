"""Retry: only your own run, and only while it waits for the AI."""
import asyncio

import httpx
import pytest

from app import config, db
from app.main import app
from app.models.aiModel import AiReply
from app.repositories import runRepo, stepRepo
from app.services import aiService, directorService

REAL_START = directorService.start  # saved before conftest replaces it


async def retry(run_id):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(f"/runs/{run_id}/retry")


async def make_run(status, wait_reason=None, user_id=1):
    run_id = await runRepo.create_run(user_id, "bug", config.RUNS_DIR)
    async with db.pool.acquire() as conn:
        await conn.execute("UPDATE runs SET status = $1, wait_reason = $2 WHERE id = $3",
                           status, wait_reason, run_id)
    return run_id


async def status_of(run_id):
    async with db.pool.acquire() as conn:
        return await conn.fetchval("SELECT status FROM runs WHERE id = $1", run_id)


async def test_a_run_waiting_for_the_ai_is_queued_again():
    run_id = await make_run("waiting", "ai_unavailable")
    assert (await retry(run_id)).status_code == 200
    assert await status_of(run_id) == "queued"


async def test_a_run_waiting_for_setup_is_queued_again():
    run_id = await make_run("waiting", "setup_failed")
    assert (await retry(run_id)).status_code == 200


async def test_pressing_twice_starts_it_once(monkeypatch):
    started = []
    monkeypatch.setattr(directorService, "start", lambda *args: started.append(args))
    run_id = await make_run("waiting", "ai_unavailable")
    replies = await asyncio.gather(retry(run_id), retry(run_id))
    assert sorted(r.status_code for r in replies) == [200, 409] and len(started) == 1


@pytest.mark.parametrize("status, wait_reason, words", [
    ("waiting", "more_details", "nothing to retry"),
    ("queued", None, "still working"), ("running", None, "still working"),
    ("successful", None, "already finished"), ("failed", None, "already finished")])
async def test_other_runs_are_left_alone(status, wait_reason, words):
    run_id = await make_run(status, wait_reason)
    reply = await retry(run_id)
    assert reply.status_code == 409 and words in reply.json()["detail"]
    assert await status_of(run_id) == status


async def test_cannot_retry_another_users_run():
    async with db.pool.acquire() as conn:
        other = await conn.fetchval(
            "INSERT INTO users (email, password_hash) VALUES ('o@o', 'x') RETURNING id")
    run_id = await make_run("waiting", "ai_unavailable", other)
    assert (await retry(run_id)).status_code == 404
    assert await status_of(run_id) == "waiting"


async def test_the_search_continues_with_its_notes(monkeypatch):
    run_id = await runRepo.create_run(1, "total is wrong", config.RUNS_DIR)
    clean = config.RUNS_DIR / str(run_id) / "clean"
    clean.mkdir(parents=True)
    (clean / "A.java").write_text("class A {}")
    prompts = []
    replies = [AiReply("ok", '{"action": "search", "word": "class"}'),
               AiReply("ai_unavailable"),
               AiReply("ok", '{"action": "answer", "found": false}')]

    async def ask(run_id, role, prompt):
        prompts.append(prompt)
        return replies.pop(0)

    monkeypatch.setattr(aiService, "ask", ask)
    await directorService.run(run_id)
    assert await status_of(run_id) == "waiting"

    monkeypatch.setattr(directorService, "start", REAL_START)
    assert (await retry(run_id)).status_code == 200
    await asyncio.gather(*directorService._tasks)

    assert "searched for 'class'" in prompts[-1]  # it did not begin again
    assert "trying again" in await stepRepo.get_steps(run_id)
