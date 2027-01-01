"""The AI call rules, tested with a fake provider: no real calls are made."""
import httpx
import pytest

from app import config
from app.ai import providers
from app.repositories import aiCallRepo, runRepo
from app.services import aiService


@pytest.fixture
async def run_id(monkeypatch):
    for provider in providers.PROVIDERS:
        monkeypatch.setenv(provider.key_name, "test-key")
    monkeypatch.setattr(aiService, "_resting", {})

    async def no_wait(seconds):
        pass

    monkeypatch.setattr(aiService.asyncio, "sleep", no_wait)
    return await runRepo.create_run(1, "bug", config.RUNS_DIR)


def fake(monkeypatch, *kinds):
    """The providers answer with these kinds in order. Returns who was called."""
    answers, called = list(kinds), []

    async def send(provider, prompt):
        called.append(provider.name)
        return providers.Attempt(answers.pop(0), text="hello")

    monkeypatch.setattr(providers, "send", send)
    return called


async def use_up(run_id, count, role="fixer"):
    for _ in range(count):
        await aiCallRepo.add_call(run_id, role, "gemini", "m")


async def test_first_provider_answers(run_id, monkeypatch):
    called = fake(monkeypatch, "ok")
    reply = await aiService.ask(run_id, "searcher", "hi")
    assert (reply.code, reply.text, called) == ("ok", "hello", ["gemini"])
    assert await aiCallRepo.count_calls(run_id) == 1


async def test_429_retries_twice_and_is_not_counted(run_id, monkeypatch):
    called = fake(monkeypatch, "rate_limit", "rate_limit", "rate_limit", "ok")
    assert (await aiService.ask(run_id, "searcher", "hi")).code == "ok"
    assert called == ["gemini"] * 3 + ["groq"]
    assert await aiCallRepo.count_calls(run_id) == 1


async def test_timeout_retries_once_and_is_counted(run_id, monkeypatch):
    called = fake(monkeypatch, "timeout", "timeout", "ok")
    assert (await aiService.ask(run_id, "searcher", "hi")).code == "ok"
    assert called == ["gemini", "gemini", "groq"]
    assert await aiCallRepo.count_calls(run_id) == 3


async def test_mixed_failures_still_give_one_retry(run_id, monkeypatch):
    called = fake(monkeypatch, "server_error", "timeout", "ok")
    await aiService.ask(run_id, "searcher", "hi")
    assert called == ["gemini", "gemini", "groq"]


async def test_failed_provider_is_skipped_for_a_while(run_id, monkeypatch):
    called = fake(monkeypatch, "timeout", "timeout", "ok", "ok")
    await aiService.ask(run_id, "searcher", "hi")
    await aiService.ask(run_id, "searcher", "hi")
    assert called == ["gemini", "gemini", "groq", "groq"]


async def test_it_is_tried_again_after_the_rest(run_id, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(aiService.time, "monotonic", lambda: now[0])
    called = fake(monkeypatch, "daily_limit", "ok", "ok")
    await aiService.ask(run_id, "searcher", "hi")
    now[0] += config.AI_REST_SECONDS + 1
    await aiService.ask(run_id, "searcher", "hi")
    assert called == ["gemini", "groq", "gemini"]


async def test_all_resting_are_still_tried(run_id, monkeypatch):
    called = fake(monkeypatch, "rejected", "rejected", "rejected", "ok")
    assert (await aiService.ask(run_id, "searcher", "hi")).code == "ai_unavailable"
    assert (await aiService.ask(run_id, "searcher", "hi")).code == "ok"
    assert called == ["gemini", "groq", "openrouter", "gemini"]


def test_answer_left_in_the_reasoning_is_used():
    def reply(reasoning):
        message = {"content": "", "reasoning": reasoning}
        return providers.read_response(httpx.Response(200, json={"choices": [{"message": message}]}))

    found = reply('Let us read Cart.java.{"action":"read","file":"Cart.java"}')
    assert (found.kind, found.text) == ("ok", '{"action":"read","file":"Cart.java"}')
    assert reply('I could send {"action":"search"} but first I must think').kind == "server_error"


async def test_daily_limit_switches_at_once(run_id, monkeypatch):
    called = fake(monkeypatch, "daily_limit", "ok")
    await aiService.ask(run_id, "searcher", "hi")
    assert called == ["gemini", "groq"]


async def test_last_call_times_out(run_id, monkeypatch):
    await use_up(run_id, 29)
    called = fake(monkeypatch, "timeout")
    assert (await aiService.ask(run_id, "searcher", "hi")).code == "call_limit"
    assert called == ["gemini"]  # Groq is not called


async def test_no_calls_left(run_id, monkeypatch):
    await use_up(run_id, 30)
    called = fake(monkeypatch)
    assert (await aiService.ask(run_id, "searcher", "hi")).code == "call_limit"
    assert called == []


async def test_searcher_stops_at_its_share(run_id, monkeypatch):
    await use_up(run_id, 15, "searcher")
    called = fake(monkeypatch, "ok")
    assert (await aiService.ask(run_id, "searcher", "hi")).code == "searcher_limit"
    assert called == []
    # the other agents can still use the shared calls
    assert (await aiService.ask(run_id, "fixer", "hi")).code == "ok"


async def test_all_providers_fail(run_id, monkeypatch):
    fake(monkeypatch, "rejected", "rejected", "rejected")
    assert (await aiService.ask(run_id, "searcher", "hi")).code == "ai_unavailable"


def test_reading_responses():
    read = providers.read_response
    ok = httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})
    assert (read(ok).kind, read(ok).text) == ("ok", "hi")
    assert read(httpx.Response(429, text="10 requests per minute")).kind == "rate_limit"
    assert read(httpx.Response(429, text="free-models-per-day")).kind == "daily_limit"
    assert read(httpx.Response(503)).kind == "server_error"
    assert read(httpx.Response(401, text="bad key")).kind == "rejected"
    assert read(httpx.Response(200, json={"choices": []})).kind == "server_error"
