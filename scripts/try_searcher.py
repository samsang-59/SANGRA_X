"""Watch the real searcher look for a planted bug.  Run: python -m scripts.try_searcher

Uses real AI calls (usually about 5). Uses the test database, which is wiped first.
"""
import asyncio
import os
import tempfile
from pathlib import Path

from app import db
from app.repositories import aiCallRepo, runRepo
from app.services import searcherService

TEST_URL = os.getenv("TEST_DATABASE_URL", "postgresql://agent:agent@localhost:5433/codeagent_test")
BUG = "The cart total is wrong when a discount is applied."

SOURCES = {
    "pom.xml": "<project/>\n",
    "src/main/java/Cart.java": """public class Cart {
    public int total(int price) {
        return price - DiscountService.discount(price, 10);
    }
}
""",
    "src/main/java/DiscountService.java": """public class DiscountService {
    public static int discount(int price, int rate) {
        return MathUtil.percent(price, rate);
    }
}
""",
    "src/main/java/MathUtil.java": """public class MathUtil {
    public static int percent(int value, int rate) {
        return value * (rate / 100);
    }
}
""",
    "src/main/java/Payment.java": """public class Payment {
    public boolean pay(int price) {
        return price > 0;
    }
}
""",
}


async def show(message: str):
    print("  -", message)


async def main():
    await db.connect(TEST_URL)
    async with db.pool.acquire() as conn:
        await conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        await conn.execute(Path("db/01_schema.sql").read_text())
        await conn.execute("INSERT INTO users (email, password_hash) VALUES ('t@t', 'x')")

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name, code in SOURCES.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(code)
        run_id = await runRepo.create_run(1, BUG, root)

        print("Bug:", BUG)
        result = await searcherService.find_bug(run_id, BUG, root, show)
        print("Result:", result.code)
        for key, value in (result.location or {}).items():
            print(f"  {key}: {value}")
        print("AI calls counted:", await aiCallRepo.count_calls(run_id))
        async with db.pool.acquire() as conn:
            for row in await conn.fetch(
                    "SELECT provider, count(*) AS calls FROM ai_calls GROUP BY provider"):
                print(f"  {row['provider']}: {row['calls']}")
    await db.close()


asyncio.run(main())
