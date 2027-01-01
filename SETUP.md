# Setup

What works today: **submit a bug** (backend and screen) and the searcher agent (run it with `python -m scripts.try_searcher`; it is not in the screen yet).

```
upload ZIP + bug description -> checks -> Java Maven? -> clean copy -> run saved as 'queued'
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
