from app import config, db
from app.repositories import runRepo


async def test_no_run_at_first():
    assert await runRepo.get_open_run(1) is None


async def test_create_then_get():
    run_id = await runRepo.create_run(1, "login fails", config.RUNS_DIR)
    run = await runRepo.get_open_run(1)
    assert run == {"id": run_id, "status": "queued",
                   "code_path": str(config.RUNS_DIR / str(run_id))}


async def test_second_run_is_refused():
    await runRepo.create_run(1, "a", config.RUNS_DIR)
    assert await runRepo.create_run(1, "b", config.RUNS_DIR) is None


async def test_replace_old_run():
    old = await runRepo.create_run(1, "a", config.RUNS_DIR)
    new = await runRepo.create_run(1, "b", config.RUNS_DIR, replace_run_id=old)
    assert new != old
    assert (await runRepo.get_open_run(1))["id"] == new


async def test_delete_run():
    run_id = await runRepo.create_run(1, "a", config.RUNS_DIR)
    await runRepo.delete_run(run_id)
    assert await runRepo.get_open_run(1) is None
