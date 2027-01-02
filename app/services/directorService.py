"""The code director: plain code that decides what happens next in a run."""
import asyncio
import logging
from pathlib import Path

from app import config
from app.repositories import runRepo, stepRepo
from app.sandbox import containers
from app.services import baselineService, searcherService, watcherService

log = logging.getLogger(__name__)

# search result -> (run status, wait reason, last message for the user)
OUTCOMES = {
    "found": ("successful", None, "search finished"),  # until the test writer exists
    "not_found": ("waiting", "more_details", "please give more details about the bug"),
    "searcher_limit": ("waiting", "more_details",
                       "the searcher used all its calls; please tell which file and function"),
    "ai_unavailable": ("waiting", "ai_unavailable",
                       "the AI service is not answering; retry later"),
    "call_limit": ("failed", None, "no AI calls left; start a new run"),
    "bad_reply": ("failed", None, "the AI kept replying wrongly"),
}

_tasks: set[asyncio.Task] = set()  # Python may drop a task that nothing points to


def start(run_id: int, opening: str | None = None) -> None:
    """Begin the run in the background and return at once."""
    task = asyncio.create_task(run(run_id, opening))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def stop_all() -> None:
    """Server is shutting down: stop the background work."""
    for task in _tasks:
        task.cancel()
    await asyncio.gather(*_tasks, return_exceptions=True)


async def recover() -> None:
    """Server just started: pick up the runs it was cut off from."""
    await containers.remove_leftovers()
    to_start, failed = await runRepo.recover_runs(config.MAX_RESTARTS)
    for run_id in failed:
        await stepRepo.add_step(run_id, "the server restarted too many times; start a new run")
    for run_id in to_start:
        start(run_id)


async def run(run_id: int, opening: str | None = None) -> None:
    job = await runRepo.start_run(run_id)  # queued -> running
    if job is None:
        return  # deleted, or already started

    async def save(message: str):
        await stepRepo.add_step(run_id, message)
        watcherService.notify(run_id)  # tell whoever is watching

    try:
        await save(opening or ("continuing after a server restart" if job["restart_count"]
                               else "run started"))
        run_dir = Path(job["code_path"])
        ended = await baselineService.prepare(run_id, run_dir, save)
        if ended:
            status, wait_reason, message = ended
        else:
            await save("searching your code")
            result = await searcherService.find_bug(
                run_id, job["bug_description"], run_dir / "clean", on_step=save)
            status, wait_reason, message = OUTCOMES[result.code]
    except Exception:  # never leave a run "running" for ever
        log.exception("run %s failed", run_id)
        status, wait_reason, message = "failed", None, "something went wrong on our side"
    await save(message)
    await runRepo.end_run(run_id, status, wait_reason)
    watcherService.notify(run_id)  # the status changed
