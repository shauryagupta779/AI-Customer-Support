# How to Test the AI Customer Support Project

This guide covers local setup, evaluation runs, dashboard checks, and a full Gmail test. The full Gmail test can send an actual reply, so start with a dedicated test inbox.

## Before you start

From the repository root, install the locked dependencies:

```bash
uv sync --locked
```

Make sure `.env` contains the Gemini API key, Gmail OAuth credentials, Supabase `DATABASE_URL`, and a non-empty `DASHBOARD_PASSWORD`. Do not commit `.env` or `credentials.json`.

If the database schema has not been created yet, run `supabase/migrations/20261217135505_create_tables.sql` in the Supabase SQL Editor. Then load the knowledge base:

```bash
uv run --locked python scripts/seed_knowledge_base.py
```

If your terminal reports that an active `VIRTUAL_ENV` belongs to another project, run `deactivate` and use the `uv run` commands in this guide. `uv` will use this repository's `.venv`.

## Run the evaluations

Run the golden email set:

```bash
uv run --locked python -m evals.run_evals
```

The evals call the configured Gemini models and read knowledge base entries from Supabase. They do not read Gmail or send messages. They can use your Gemini API quota. If you see `429 RESOURCE_EXHAUSTED`, wait for the quota window to reset before retrying. If a case fails without a provider error, review its expected section/action in `evals/golden_emails.py` and the relevant AI instructions in `app/ai/`.

## Run the dashboard and API

In **Terminal 1**, start the local FastAPI server and leave it open:

```bash
uv run --locked fastapi run app/main.py --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` and sign in with `DASHBOARD_USERNAME` and `DASHBOARD_PASSWORD` from `.env`. The dashboard is served by FastAPI; it does not need a separate frontend process.

Check the health endpoint in another terminal or browser:

```bash
curl http://127.0.0.1:8000/health
```

It should return `{"status":"ok"}`.

## Test Gmail processing

The poller can read, label, and reply to Gmail messages. Use a dedicated test Gmail inbox, and send a test message from a different account. Avoid using a personal or production support inbox.

In **Terminal 2**, start the poller and leave it open:

```bash
uv run --locked python -m app.poller
```

Within `POLL_INTERVAL_SECONDS`, the poller should process the message. Check its logs, the reply in the test sender's inbox, and the event/ticket in the dashboard. Stop the worker with `Ctrl+C` when finished.

The dashboard's **Check inbox now** button also runs one real poll. It can send replies, so only use it with the dedicated test inbox. Run only one poller at a time; do not run this worker and the Compose poller simultaneously.

## Run both services with Docker Compose instead

If Docker is installed, Compose starts the API and poller together. This replaces the two local commands above; do not start another poller separately.

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f poller
```

The API is bound to loopback port 8080. Open `http://127.0.0.1:8080` locally. Stop the containers with `docker compose down`.

## What is and is not covered

- The golden evals check AI classification and decision behavior against 18 examples.
- The health endpoint checks that FastAPI starts.
- The dashboard lets you inspect stored events/tickets and edit knowledge base entries.
- The Gmail test exercises OAuth, Gmail access, the database, Gemini, and reply sending together.

Passing the evals does not prove Gmail credentials or reply sending work. Keep the real Gmail end-to-end test separate and use a test inbox.
