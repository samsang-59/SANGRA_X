"""Check each key and model with one tiny real call.  Run: python -m scripts.ping_ai"""
import asyncio

from app.ai import providers


async def main():
    for provider in providers.PROVIDERS:
        attempt = await providers.send(provider, "Reply with the single word: ready")
        result = attempt.text.strip()[:60] if attempt.kind == "ok" else attempt.detail[:300]
        print(f"{provider.name:11} {provider.model:22} {attempt.kind:12} {result}")


asyncio.run(main())
