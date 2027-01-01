"""Live steps: old steps first, then new ones as they happen, then the end."""
import asyncio

import httpx

from app import config, db
from app.main import app
from app.repositories import runRepo, stepRepo
from app.services import eventService, watcherService


async def make_run(*messages, status="running"):
    run_id = await runRepo.create_run(1, "bug", config.RUNS_DIR)
    for message in messages:
        await stepRepo.add_step(run_id, message)
    await set_status(run_id, status)
    return run_id


async def set_status(run_id, status):
    async with db.pool.acquire() as conn:
        await conn.execute("UPDATE runs SET status = $1 WHERE id = $2", status, run_id)


async def get(path, headers=None):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path, headers=headers)


async def test_finished_run_sends_all_steps_then_end():
    run_id = await make_run("one", "two", status="successful")
    reply = await get(f"/runs/{run_id}/events")
    assert reply.headers["content-type"].startswith("text/event-stream")
    assert reply.text == (
        'id: 1\nevent: step\ndata: {"message": "one"}\n\n'
        'id: 2\nevent: step\ndata: {"message": "two"}\n\n'
        'event: end\ndata: {"status": "successful", "waitReason": null}\n\n')


async def test_reconnect_gets_only_what_it_missed():
    run_id = await make_run("one", "two", "three", status="successful")
    for reply in (await get(f"/runs/{run_id}/events?after=2"),
                  await get(f"/runs/{run_id}/events", {"Last-Event-ID": "2"})):
        assert '"three"' in reply.text and '"two"' not in reply.text


async def test_unknown_or_other_users_run_is_404():
    assert (await get("/runs/999/events")).status_code == 404
    run_id = await make_run("one")
    assert await eventService.watch(2, run_id) is None


async def test_new_steps_arrive_while_watching():
    run_id = await make_run("one")
    events = await eventService.watch(1, run_id)
    assert await anext(events) == ("step", 1, "one")

    waiting = asyncio.ensure_future(anext(events))
    await asyncio.sleep(0.1)
    assert not waiting.done()  # nothing new: it just waits

    await stepRepo.add_step(run_id, "two")
    watcherService.notify(run_id)
    assert await asyncio.wait_for(waiting, 2) == ("step", 2, "two")

    await set_status(run_id, "failed")
    watcherService.notify(run_id)
    assert await anext(events) == ("end", "failed", None)
    assert [e async for e in events] == []
    assert run_id not in watcherService._watchers  # removed from the note


async def test_quiet_run_gets_a_ping_and_closing_cleans_up(monkeypatch):
    monkeypatch.setattr(config, "PING_SECONDS", 0.05)
    run_id = await make_run()
    events = await eventService.watch(1, run_id)
    assert await anext(events) == ("ping",)
    await events.aclose()  # the browser went away
    assert run_id not in watcherService._watchers


async def test_the_screen_can_find_the_current_run():
    assert (await get("/runs/current")).json() == {"run": None}
    run_id = await make_run("one")
    assert (await get("/runs/current")).json() == {
        "run": {"runId": run_id, "status": "running", "waitReason": None}}
