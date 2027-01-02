"""The director: starts a queued run, saves steps, sets the final status."""
import asyncio

import pytest

from app import config, db
from app.models.aiModel import AiReply
from app.models.searchModel import SearchResult
from app.repositories import runRepo, stepRepo
from app.services import aiService, directorService, searcherService
from tests.test_submit import GOOD, post

REAL_START = directorService.start  # saved before conftest replaces it


def fake_search(code):
    async def find_bug(run_id, bug, root, on_step=None):
        await on_step("read A.java")
        return SearchResult(code)
    return find_bug


async def row():
    async with db.pool.acquire() as conn:
        return await conn.fetchrow("SELECT status, wait_reason, expires_at FROM runs")


@pytest.mark.parametrize("code", list(directorService.OUTCOMES))
async def test_result_sets_status_and_steps(monkeypatch, code):
    monkeypatch.setattr(searcherService, "find_bug", fake_search(code))
    run_id = await runRepo.create_run(1, "bug", config.RUNS_DIR)

    await directorService.run(run_id)

    status, wait_reason, message = directorService.OUTCOMES[code]
    run = await row()
    assert (run["status"], run["wait_reason"]) == (status, wait_reason)
    assert (run["expires_at"] is not None) == (status == "waiting")
    assert await stepRepo.get_steps(run_id) == ["run started", "searching your code", "read A.java", message]


async def test_a_crash_marks_the_run_failed(monkeypatch):
    async def crash(*args, **kwargs):
        raise RuntimeError("boom")
    monkeypatch.setattr(searcherService, "find_bug", crash)
    run_id = await runRepo.create_run(1, "bug", config.RUNS_DIR)
    await directorService.run(run_id)
    assert (await row())["status"] == "failed"


async def test_a_run_is_started_only_once(monkeypatch):
    monkeypatch.setattr(searcherService, "find_bug", fake_search("found"))
    run_id = await runRepo.create_run(1, "bug", config.RUNS_DIR)
    await directorService.run(run_id)
    await directorService.run(run_id)
    assert len(await stepRepo.get_steps(run_id)) == 4


async def test_submit_replies_before_the_search_ends(monkeypatch):
    search_may_end = asyncio.Event()

    async def slow(run_id, bug, root, on_step=None):
        assert (root / "pom.xml").is_file()  # it gets the project folder
        await search_may_end.wait()
        return SearchResult("found")

    monkeypatch.setattr(searcherService, "find_bug", slow)
    monkeypatch.setattr(directorService, "start", REAL_START)

    reply = await post(GOOD)  # returns although the search is still going
    await asyncio.sleep(0.2)
    assert reply.status_code == 201 and (await row())["status"] == "running"

    search_may_end.set()
    await asyncio.gather(*directorService._tasks)
    assert (await row())["status"] == "successful"


async def test_after_a_restart_the_run_continues_with_its_notes(monkeypatch):
    run_id = await runRepo.create_run(1, "total is wrong", config.RUNS_DIR)
    clean = config.RUNS_DIR / str(run_id) / "clean"
    clean.mkdir(parents=True)
    (clean / "A.java").write_text("class A {}")
    prompts = []
    replies = [AiReply("ok", '{"action": "search", "word": "class"}')]

    async def ask(run_id, role, prompt):
        prompts.append(prompt)
        if replies:
            return replies.pop()
        if len(prompts) == 2:
            raise asyncio.CancelledError  # the server stops here
        return AiReply("ok", '{"action": "answer", "found": false}')

    monkeypatch.setattr(aiService, "ask", ask)
    with pytest.raises(asyncio.CancelledError):
        await directorService.run(run_id)
    assert (await row())["status"] == "running"  # left behind, as after a crash

    monkeypatch.setattr(directorService, "start", REAL_START)
    await directorService.recover()
    await asyncio.gather(*directorService._tasks)

    assert "searched for 'class'" in prompts[-1]  # the new call knows what was done
    assert (await row())["status"] == "waiting"
    assert "continuing after a server restart" in await stepRepo.get_steps(run_id)


async def test_third_restart_fails_the_run():
    run_id = await runRepo.create_run(1, "bug", config.RUNS_DIR)
    for expected in ["queued", "queued", "failed"]:
        await runRepo.start_run(run_id)
        await directorService.recover()  # start() does nothing here
        assert (await row())["status"] == expected
    assert "too many times" in (await stepRepo.get_steps(run_id))[-1]
