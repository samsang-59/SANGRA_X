"""The baseline step: what stops a run, what can be retried, what is kept."""
import pytest

from app import config, db
from app.models.mavenModel import CaseResult, MavenResult
from app.repositories import runRepo, stepRepo
from app.services import baselineService, directorService, mavenService, searcherService
from app.models.searchModel import SearchResult

REAL_PREPARE = baselineService.prepare  # saved before conftest replaces it
GREEN = MavenResult("finished", [CaseResult("A.one", "passed"), CaseResult("A.two", "failed")], 11.0)


def fake_maven(monkeypatch, download="ready", tests=GREEN):
    calls = []

    async def fake_download(run_dir):
        calls.append("download")
        return MavenResult(download, detail="[ERROR] why")

    async def fake_tests(run_dir):
        calls.append("tests")
        return tests

    monkeypatch.setattr(mavenService, "download", fake_download)
    monkeypatch.setattr(mavenService, "run_tests", fake_tests)
    return calls


async def run_it(monkeypatch):
    searches = []

    async def find_bug(*args, **kwargs):
        searches.append(1)
        return SearchResult("found")

    monkeypatch.setattr(baselineService, "prepare", REAL_PREPARE)
    monkeypatch.setattr(searcherService, "find_bug", find_bug)
    run_id = await runRepo.create_run(1, "bug", config.RUNS_DIR)
    await directorService.run(run_id)
    async with db.pool.acquire() as conn:
        row = await conn.fetchrow("SELECT status, wait_reason FROM runs")
    return run_id, (row["status"], row["wait_reason"]), len(searches)


async def test_a_good_baseline_is_saved_and_the_search_starts(monkeypatch):
    fake_maven(monkeypatch)
    run_id, state, searches = await run_it(monkeypatch)
    assert searches == 1 and state == ("successful", None)
    assert (await runRepo.get_baseline(run_id))["seconds"] == 11.0
    assert "your tests: 1 passed, 1 already failing" in await stepRepo.get_steps(run_id)


async def test_it_is_not_run_twice(monkeypatch):
    calls = fake_maven(monkeypatch)
    run_id, _, _ = await run_it(monkeypatch)

    async def say(message):
        pass

    assert await REAL_PREPARE(run_id, config.RUNS_DIR, say) is None
    assert calls == ["download", "tests"]


@pytest.mark.parametrize("download, tests, state", [
    ("download_failed", None, ("waiting", "setup_failed")),
    ("timeout", None, ("waiting", "setup_failed")),
    ("runner_error", None, ("waiting", "setup_failed")),
    ("build_failed", None, ("failed", None)),
    ("ready", "runner_error", ("waiting", "setup_failed")),
    ("ready", "compile_error", ("failed", None)),
    ("ready", "timeout", ("failed", None)),
    ("ready", "out_of_memory", ("failed", None))])
async def test_problems_stop_the_run_before_any_ai_call(monkeypatch, download, tests, state):
    fake_maven(monkeypatch, download, MavenResult(tests) if tests else GREEN)
    _, got, searches = await run_it(monkeypatch)
    assert got == state and searches == 0
