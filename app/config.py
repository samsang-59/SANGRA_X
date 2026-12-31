import os
from pathlib import Path

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://agent:agent@localhost:5433/codeagent")
RUNS_DIR = Path(os.getenv("RUNS_DIR", "runs")).resolve()

# Limits from CN_Design.md
MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_UNZIPPED_BYTES = 200 * 1024 * 1024
MAX_FILES = 5000
