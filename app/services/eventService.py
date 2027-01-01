"""Live steps: what one watching connection should send next."""
import asyncio

from app import config
from app.repositories import runRepo, stepRepo
from app.services import watcherService

STOPPED = ("waiting", "successful", "failed")  # no more steps will come


async def watch(user_id: int, run_id: int, after: int = 0):
    """None if this user has no such run, else the events from step `after` onwards."""
    if await runRepo.get_run(run_id, user_id) is None:
        return None
    return _events(user_id, run_id, after)


async def _events(user_id: int, run_id: int, after: int):
    """Yields ("step", number, message), ("ping",) and finally ("end", status, wait_reason)."""
    bell = watcherService.subscribe(run_id)  # first, so no step can slip past us
    try:
        while True:
            bell.clear()
            # status before steps: a stopped run has already saved all of its steps
            run = await runRepo.get_run(run_id, user_id)
            if run is None:  # cancelled
                yield ("end", "cancelled", None)
                return
            for number, message in await stepRepo.get_steps_after(run_id, after):
                after = number
                yield ("step", number, message)
            if run["status"] in STOPPED:
                yield ("end", run["status"], run["wait_reason"])
                return
            try:
                await asyncio.wait_for(bell.wait(), config.PING_SECONDS)
            except TimeoutError:
                yield ("ping",)  # keeps a quiet connection from being closed
    finally:  # also when the browser goes away
        watcherService.unsubscribe(run_id, bell)
