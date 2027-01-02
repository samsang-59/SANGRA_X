import os
from pathlib import Path


def _load_env(path: Path = Path(".env")) -> None:
    """Read KEY=value lines from .env. Variables already set win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, found, value = line.partition("=")
        if found and not name.strip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


_load_env()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://agent:agent@localhost:5433/codeagent")
RUNS_DIR = Path(os.getenv("RUNS_DIR", "runs")).resolve()

# Limits from CN_Design.md
MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_UNZIPPED_BYTES = 200 * 1024 * 1024
MAX_FILES = 5000

# AI calls (AI_Layer.md)
MAX_AI_CALLS = 30          # per run
MAX_SEARCHER_CALLS = 15    # the searcher's share of those
AI_TIMEOUT_SECONDS = 60
RETRIES_429 = 2            # "too many requests": cheap to retry
RETRIES_TIMEOUT = 1        # costs 60 seconds and one call each time
AI_REST_SECONDS = 5 * 60   # a provider we gave up on is skipped this long

MAX_RESTARTS = 2  # a run cut off by more server restarts than this is failed
PING_SECONDS = 20  # live steps: send something at least this often (CN_Design.md)

# Test containers (OS_Design.md)
MAVEN_IMAGE = os.getenv("MAVEN_IMAGE", "maven:3.9-eclipse-temurin-21")
TEST_SLOTS = 3                  # containers running at once
CONTAINER_CPUS = "1"
CONTAINER_MEMORY = "1g"
DOWNLOAD_TIMEOUT_SECONDS = 5 * 60
BASELINE_TIMEOUT_SECONDS = 5 * 60
