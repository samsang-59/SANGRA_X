"""The note: which open connections are watching which run. Lives in memory (one server)."""
import asyncio

_watchers: dict[int, set[asyncio.Event]] = {}


def subscribe(run_id: int) -> asyncio.Event:
    """Add one connection to the note. Its bell rings when the run has something new."""
    bell = asyncio.Event()
    _watchers.setdefault(run_id, set()).add(bell)
    return bell


def unsubscribe(run_id: int, bell: asyncio.Event) -> None:
    bells = _watchers.get(run_id, set())
    bells.discard(bell)
    if not bells:
        _watchers.pop(run_id, None)


def notify(run_id: int) -> None:
    """Wake every connection watching this run."""
    for bell in _watchers.get(run_id, set()):
        bell.set()
