"""Talks to ONE AI provider, ONCE. No retries and no database here.

All three providers accept the same request format, so one function serves them all.
"""
import json
import os
from dataclasses import dataclass

import httpx

from app import config


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    key_name: str
    model: str


PROVIDERS = [  # tried in this order
    Provider("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
             "GEMINI_API_KEY", os.getenv("GEMINI_MODEL", "gemini-3.8-flash")),
    Provider("groq", "https://api.groq.com/openai/v1/chat/completions",
             "GROQ_API_KEY", os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")),
    Provider("openrouter", "https://openrouter.ai/api/v1/chat/completions",
             "OPENROUTER_API_KEY", os.getenv("OPENROUTER_MODEL", "openrouter/free")),
]


@dataclass
class Attempt:
    """What one try produced.

    kind: ok | rate_limit | daily_limit | timeout | server_error | unreachable | rejected
    """
    kind: str
    text: str = ""
    detail: str = ""


async def send(provider: Provider, prompt: str) -> Attempt:
    headers = {"Authorization": f"Bearer {os.getenv(provider.key_name, '')}"}
    body = {"model": provider.model, "messages": [{"role": "user", "content": prompt}]}
    if "gpt-oss" in provider.model:
        body["reasoning_effort"] = "low"  # think less, answer sooner
    try:
        async with httpx.AsyncClient(timeout=config.AI_TIMEOUT_SECONDS) as client:
            response = await client.post(provider.url, headers=headers, json=body)
    except (httpx.ConnectError, httpx.ConnectTimeout) as error:  # never reached them
        return Attempt("unreachable", detail=type(error).__name__)
    except httpx.TimeoutException:
        return Attempt("timeout")
    except httpx.HTTPError as error:
        return Attempt("server_error", detail=type(error).__name__)
    return read_response(response)


def _answer_left_in_reasoning(reasoning: str) -> str | None:
    """gpt-oss sometimes ends its thinking with the JSON answer and leaves the reply empty."""
    reasoning = reasoning.rstrip()
    for start, char in enumerate(reasoning):
        if char == "{":
            try:
                if isinstance(json.loads(reasoning[start:]), dict):  # must be the very end
                    return reasoning[start:]
            except ValueError:
                pass
    return None


def read_response(response: httpx.Response) -> Attempt:
    status, body = response.status_code, response.text[:500]
    if status == 429:
        daily = any(word in body.lower() for word in ("per day", "perday", "per-day", "daily"))
        return Attempt("daily_limit" if daily else "rate_limit", detail=body)
    if status >= 500:
        return Attempt("server_error", detail=f"{status} {body}")
    if status != 200:  # wrong key, wrong model name, bad request
        return Attempt("rejected", detail=f"{status} {body}")
    try:
        message = response.json()["choices"][0]["message"]
        text = message["content"] or _answer_left_in_reasoning(message.get("reasoning") or "")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        text = None
    if not text:
        return Attempt("server_error", detail=f"empty or unreadable reply: {body}")
    return Attempt("ok", text=text)
