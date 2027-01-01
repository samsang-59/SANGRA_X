"""Cancel: only your own run, and only while it is waiting."""
import httpx
import pytest

from app import config, db
from app.main import app
from app.repositories import runRepo


async def cancel(run_id):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(f"/runs/{run_id}/cancel")


async def make_run(status, user_id=1):
    run_id = await runRepo.create_run(user_id, "bug", config.RUNS_DIR)
    folder = config.RUNS_DIR / str(run_id)
    (folder / "clean").mkdir(parents=True)
    async with db.pool.acquire() as conn:
        await conn.execute("UPDATE runs SET status = $1 WHERE id = $2", status, run_id)
    return run_id, folder


async def test_waiting_run_is_deleted_with_its_folder():
    run_id, folder = await make_run("waiting")
    assert (await cancel(run_id)).status_code == 200
    assert await runRepo.get_open_run(1) is None and not folder.exists()


@pytest.mark.parametrize("status, words", [
    ("queued", "still working"), ("running", "still working"),
    ("successful", "already finished"), ("failed", "already finished")])
async def test_other_statuses_are_kept(status, words):
    run_id, folder = await make_run(status)
    reply = await cancel(run_id)
    assert reply.status_code == 409 and words in reply.json()["detail"]
    assert await runRepo.get_open_run(1) and folder.exists()


async def test_cannot_cancel_another_users_run():
    async with db.pool.acquire() as conn:
        other = await conn.fetchval(
            "INSERT INTO users (email, password_hash) VALUES ('o@o', 'x') RETURNING id")
    run_id, folder = await make_run("waiting", other)
    assert (await cancel(run_id)).status_code == 404
    assert await runRepo.get_open_run(other) and folder.exists()


async def test_no_such_run():
    assert (await cancel(999)).status_code == 404
