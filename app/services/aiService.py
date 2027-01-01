"""One AI call for an agent: retries, provider fallback and the call limit."""
import asyncio
import logging
import os
import random
import time

from app import config
from app.ai import providers
from app.models.aiModel import AiReply
from app.repositories import aiCallRepo

log = logging.getLogger(__name__)

# These used the provider's time or quota, so they count towards the limit.
COUNTED = {"ok", "timeout", "server_error"}


# provider name -> when it may be tried again. Kept in memory and shared by all
# runs: a provider that is slow for one run is slow for every run.
_resting: dict[str, float] = {}


def _providers_to_try() -> list[providers.Provider]:
    usable = [p for p in providers.PROVIDERS if os.getenv(p.key_name)]
    awake = [p for p in usable if _resting.get(p.name, 0) <= time.monotonic()]
    return awake or usable  # if all are resting, trying them beats giving up


def _retry_rule(kind: str) -> tuple[str, int]:
    """(which retry counter to use, how many retries it allows)"""
    if kind == "rate_limit":
        return "rate_limit", config.RETRIES_429
    if kind in ("timeout", "server_error", "unreachable"):
        return "failure", config.RETRIES_TIMEOUT  # one shared counter
    return kind, 0  # daily_limit and rejected: trying again cannot help


async def _limit_reached(run_id: int, role: str) -> str | None:
    if await aiCallRepo.count_calls(run_id) >= config.MAX_AI_CALLS:
        return "call_limit"
    if role == "searcher" and await aiCallRepo.count_calls(run_id, role) >= config.MAX_SEARCHER_CALLS:
        return "searcher_limit"
    return None


async def ask(run_id: int, role: str, prompt: str) -> AiReply:
    for provider in _providers_to_try():
        retried = {}  # retry counter -> retries used with this provider
        while True:
            limit = await _limit_reached(run_id, role)
            if limit:
                return AiReply(limit)

            attempt = await providers.send(provider, prompt)
            if attempt.kind in COUNTED:
                await aiCallRepo.add_call(run_id, role, provider.name, provider.model)
            if attempt.kind == "ok":
                _resting.pop(provider.name, None)
                return AiReply("ok", attempt.text)

            log.warning("run %s: %s %s %s", run_id, provider.name, attempt.kind, attempt.detail)
            counter, allowed = _retry_rule(attempt.kind)
            used = retried.get(counter, 0)
            if used >= allowed:
                _resting[provider.name] = time.monotonic() + config.AI_REST_SECONDS
                break  # next provider
            retried[counter] = used + 1
            # wait longer each time, plus a random part so runs do not retry together
            await asyncio.sleep(2 ** (used + 1) + random.random())

    limit = await _limit_reached(run_id, role)
    if limit:
        return AiReply(limit)
    log.error("run %s: no AI provider answered. Check the keys and providers.", run_id)
    return AiReply("ai_unavailable")
