"""Run a Maven project in containers, the way the agent will.

    python -m scripts.try_maven path/to/project.zip
"""
import asyncio
import sys
import tempfile
import zipfile
from pathlib import Path

from app import config
from app.files import remove_folder
from app.services import mavenService


async def main(path: str) -> None:
    config.RUNS_DIR.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="try-", dir=config.RUNS_DIR))
    try:
        with zipfile.ZipFile(path) as archive:  # your own ZIP: no safety checks here
            archive.extractall(run_dir / "clean")
        print("downloading libraries (internet on)...")
        result = await mavenService.download(run_dir)
        print(f"  {result.code} in {result.seconds:.0f}s")
        if result.code != "ready":
            print(result.detail)
            return
        print("running tests (internet off)...")
        result = await mavenService.run_tests(run_dir)
        print(f"  {result.code} in {result.seconds:.0f}s")
        for case in result.cases:
            print(f"    {case.status:7} {case.name}  {case.message}")
        if result.detail:
            print(result.detail)
    finally:
        remove_folder(run_dir)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
