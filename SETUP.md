# Setup

What works today: **submit a bug** and watch the searcher agent look for it, live on the screen.

```
upload ZIP + bug description -> checks -> clean copy -> run saved -> searcher runs -> live steps
```

You need Python 3.12 or newer and Docker.

## Install (once)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
docker compose up -d               # starts PostgreSQL and creates the tables
```

If your database was created before the `search_memory` column existed, add it once:

```bash
docker compose exec db psql -U agent -d codeagent -c "ALTER TABLE runs ADD COLUMN IF NOT EXISTS search_memory JSONB NOT NULL DEFAULT '{}'"
```

If your database was created before the baseline step, allow the new wait reason once:

```bash
docker compose exec db psql -U agent -d codeagent -c "ALTER TABLE runs DROP CONSTRAINT runs_wait_reason_check, ADD CONSTRAINT runs_wait_reason_check CHECK (wait_reason IN ('test_approval','fix_approval','more_details','ai_unavailable','setup_failed'))"
```

## Test containers

The agent runs each project in Docker. Download the image once (large), so the first run does not time out:

```bash
docker pull maven:3.9-eclipse-temurin-21
```

## AI keys

Create a file named `.env` in the project folder. It is ignored by git; never commit it.

```
GEMINI_API_KEY=
GROQ_API_KEY=
OPENROUTER_API_KEY=
```

A provider without a key is skipped. To check the keys with one real call each:

```bash
python -m scripts.ping_ai
```

## Test

```bash
pytest
```

## Try it

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs and use `POST /runs` with a ZIP of a Maven project.

## The screen

Needs Node.js 22 or newer. Keep the server above running, then in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.
