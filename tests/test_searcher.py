"""The searcher loop, with the AI's replies written by the test."""
import json

import pytest

from app import config, db
from app.models.aiModel import AiReply
from app.repositories import runRepo
from app.services import aiService, searcherService


@pytest.fixture
async def project(tmp_path):
    root = tmp_path / "clean"
    root.mkdir()
    (root / "Cart.java").write_text("class Cart {\n  int total() { return 0; }\n}\n")
    run_id = await runRepo.create_run(1, "total is wrong", config.RUNS_DIR)
    return run_id, root


def fake(monkeypatch, *replies):
    """The AI answers with these in order. Returns the prompts it was sent."""
    answers, prompts = list(replies), []

    async def ask(run_id, role, prompt):
        prompts.append(prompt)
        reply = answers.pop(0)
        if isinstance(reply, AiReply):
            return reply
        return AiReply("ok", reply if isinstance(reply, str) else json.dumps(reply))

    monkeypatch.setattr(aiService, "ask", ask)
    return prompts


SEARCH = {"action": "search", "word": "total"}
READ = {"action": "read", "file": "Cart.java"}
ANSWER = {"action": "answer", "found": True, "file": "Cart.java",
          "function": "total", "line": 2, "reason": "returns 0"}


async def find(project):
    run_id, root = project
    return await searcherService.find_bug(run_id, "total is wrong", root)


async def saved(run_id):
    async with db.pool.acquire() as conn:
        return json.loads(await conn.fetchval("SELECT search_list FROM runs WHERE id = $1", run_id))


async def test_search_read_answer(project, monkeypatch):
    prompts = fake(monkeypatch, SEARCH, READ, ANSWER)
    result = await find(project)
    assert (result.code, result.location["function"]) == ("found", "total")
    assert await saved(project[0]) == [result.location]
    # the third call carries the bug, the file list and both earlier steps
    for part in ("total is wrong", "Cart.java", "searched for 'total'", "2:   int total()"):
        assert part in prompts[2]


async def test_wrong_file_is_sent_back_with_the_list(project, monkeypatch):
    prompts = fake(monkeypatch, {**ANSWER, "file": "PriceUtil.java"}, READ, ANSWER)
    assert (await find(project)).code == "found"
    assert "There is no file 'PriceUtil.java'" in prompts[1]
    assert "Use a path from this list:\nCart.java" in prompts[1]


async def test_wrong_function_is_sent_back(project, monkeypatch):
    prompts = fake(monkeypatch, {**ANSWER, "function": "percent"}, READ, ANSWER)
    assert (await find(project)).code == "found"
    assert "There is no function 'percent'" in prompts[1]


async def test_gives_up_after_three_bad_replies(project, monkeypatch):
    fake(monkeypatch, "hello", "{broken", {"action": "delete"})
    assert (await find(project)).code == "bad_reply"
    assert await saved(project[0]) == []


async def test_json_inside_code_fences_is_read(project, monkeypatch):
    fake(monkeypatch, READ, "Here it is:\n```json\n" + json.dumps(ANSWER) + "\n```")
    assert (await find(project)).code == "found"


async def test_repeated_read_is_not_sent_again(project, monkeypatch):
    prompts = fake(monkeypatch, READ, READ, ANSWER)
    await find(project)
    assert "You already did this" in prompts[2]
    assert prompts[2].count("2:   int total()") == 1


async def test_answer_without_reading_is_refused(project, monkeypatch):
    prompts = fake(monkeypatch, SEARCH, ANSWER, READ, ANSWER)
    assert (await find(project)).code == "found"
    assert "Read Cart.java from line 2 before you answer" in prompts[2]


async def test_the_part_with_the_function_must_be_read(project, monkeypatch):
    filler = "// x\n" * 300
    (project[1] / "Cart.java").write_text(
        "class Cart {\n" + filler + "  int total() {\n    return 0;\n  }\n}\n")
    later = {**READ, "start": 201}
    prompts = fake(monkeypatch, READ, ANSWER, later, ANSWER)
    assert (await find(project)).code == "found"
    assert "from line 302" in prompts[2]


def test_a_call_is_not_the_function():
    lines = ['int a() {', '  return MathUtil.percent(1);', '  String s = "}";', '}',
             'static int percent(int v)', '{', '  return v;', '}']
    assert searcherService.function_ranges(lines, "percent") == [range(5, 9)]
    assert searcherService.function_ranges(lines, "a") == [range(1, 5)]


async def test_cannot_find(project, monkeypatch):
    fake(monkeypatch, {"action": "answer", "found": False, "reason": "unclear"})
    assert (await find(project)).code == "not_found"


async def test_limit_stops_the_loop(project, monkeypatch):
    fake(monkeypatch, SEARCH, AiReply("searcher_limit"))
    assert (await find(project)).code == "searcher_limit"
