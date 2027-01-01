"""One AI call for an agent: retries, provider fallback and the call limit."""
import asyncio
import logging
import os
import random

from app import config
from app.ai import providers
from app.models.aiModel import AiReply
from app.repositories import aiCallRepo

log = logging.getLogger(__name__)

# These used the provider's time or quota, so they count towards the limit.
COUNTED = {"ok", "timeout", "server_error"}


def _retries_for(kind: str) -> int:
    if kind == "rate_limit":
        return config.RETRIES_429
    if kind in ("timeout", "server_error", "unreachable"):
        return config.RETRIES_TIMEOUT
    return 0  # daily_limit and rejected: trying again cannot help


async def _limit_reached(run_id: int, role: str) -> str | None:
    if await aiCallRepo.count_calls(run_id) >= config.MAX_AI_CALLS:
        return "call_limit"
    if role == "searcher" and await aiCallRepo.count_calls(run_id, role) >= config.MAX_SEARCHER_CALLS:
        return "searcher_limit"
    return None


async def ask(run_id: int, role: str, prompt: str) -> AiReply:
    for provider in providers.PROVIDERS:
        if not os.getenv(provider.key_name):
            log.warning("%s skipped: %s is not set", provider.name, provider.key_name)
            continue
        retried = {}  # failure kind -> retries used with this provider
        while True:
            limit = await _limit_reached(run_id, role)
            if limit:
                return AiReply(limit)

            attempt = await providers.send(provider, prompt)
            if attempt.kind in COUNTED:
                await aiCallRepo.add_call(run_id, role, provider.name, provider.model)
            if attempt.kind == "ok":
                return AiReply("ok", attempt.text)

            log.warning("run %s: %s %s %s", run_id, provider.name, attempt.kind, attempt.detail)
            used = retried.get(attempt.kind, 0)
            if used >= _retries_for(attempt.kind):
                break  # next provider
            retried[attempt.kind] = used + 1
            # wait longer each time, plus a random part so runs do not retry together
            await asyncio.sleep(2 ** (used + 1) + random.random())

    limit = await _limit_reached(run_id, role)
    if limit:
        return AiReply(limit)
    log.error("run %s: no AI provider answered. Check the keys and providers.", run_id)
    return AiReply("ai_unavailable")
