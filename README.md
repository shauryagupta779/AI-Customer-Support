# AI Customer Support

An email support assistant for Harbor & Pine, a home and outdoor store that sells through Amazon. It polls a Gmail inbox, classifies each new message, answers questions covered by a product and policy knowledge base, and hands sensitive or unsupported cases to a human colleague.

The application includes a Gmail polling worker, a FastAPI API, a protected admin dashboard, and Docker Compose configuration for running the API and worker as separate services.

## How it works

1. The poller searches the Gmail inbox for messages without the `ai-processed` label.
2. Safety guards skip messages sent by the account itself and automated, bulk, or list mail.
3. The app claims each message in Postgres so repeated polling does not process completed or in-progress messages twice. Failed messages can be retried, up to three attempts.
4. A classifier chooses a knowledge base section and identifies cases that need a person. The reply agent retrieves relevant knowledge base entries from Postgres and drafts a plain-text response.
5. Python rules check for attachments, missing facts, unsupported answers, promised actions, and product issue next steps. The system either replies with an answer or escalates with an acknowledgement.
6. Gmail labels mark processed and human-owned threads. Postgres stores processing events, tickets, messages, and the knowledge base.

For escalated cases, the system sends the customer an acknowledgement and adds the `needs-human` label. It does not itself arrange refunds, replacements, shipments, or calls. A colleague is expected to take over the thread and remove the escalation label when appropriate.

## What is implemented

- Gmail API access using OAuth refresh-token credentials; the app creates `ai-processed` and `needs-human` labels when needed.
- Inbox polling, message/thread retrieval, reply formatting, quoted-text removal, attachment detection, and reply sending.
- Guards against replying to the account's own mail, sent messages, and automated/bulk/list mail.
- AI classification and structured reply generation using configurable Pydantic AI models. The current defaults use Gemini through Google AI Studio.
- Human-escalation rules for refund requests, order-status questions, angry or abusive messages, requests for a person, safety concerns, legal threats, attachments, prompt injection, and unsupported topics.
- Knowledge base content covering brand voice, escalation rules, paddle boards, shelving, returns and warranty, and shipping.
- Deterministic next-step rules for reported product issues, including paddle-board valve checks and shelving part details.
- Postgres schema and migration for events, tickets, messages, and knowledge base entries, with a script to load the Markdown knowledge base.
- A FastAPI `GET /health` endpoint.
- A password-protected admin dashboard for viewing processing events and tickets, reading message history, editing knowledge-base entries, and manually polling Gmail.
- A Docker image and Compose setup for the API and always-on poller.
- A set of 18 golden email evaluation cases and a command-line evaluation runner.
- Helper scripts for Gmail OAuth setup, a Gmail connectivity/send check, and trying the decision pipeline.

## Requirements

- Python 3.13
- [uv](https://docs.astral.sh/uv/)
- A Gmail account and Google Cloud OAuth client with the Gmail API enabled
- A Postgres database; the repository includes a Supabase local configuration and SQL migration
- A Gemini API key, or credentials for another configured Pydantic AI provider

## Local setup

Install dependencies and create a local environment file if you do not already have one:

```bash
uv sync --locked
cp .env.example .env
```

Fill in `.env` with the Google OAuth client ID and secret, a Gmail refresh token, the Postgres connection string, and a model provider API key. The current defaults use Gemini through Google AI Studio (`GOOGLE_API_KEY`). Keep `.env` and `credentials.json` private; both are ignored by Git.

To obtain a refresh token, create/download an OAuth client JSON file named `credentials.json` in the repository root, enable the Gmail API in its Google Cloud project, then run:

```bash
uv run python scripts/get_refresh_token.py
```

Copy the printed client ID, client secret, and refresh token values into `.env`. The OAuth scope is `gmail.modify`, which permits the app to read and label mail and send replies. Use a test mailbox before connecting an operational support inbox.

Apply `supabase/migrations/20261217135505_create_tables.sql` to your Postgres database. Set `DATABASE_URL` in `.env` to a connection string that can reach that database, then load or refresh the Markdown knowledge base:

```bash
uv run --locked python -m scripts.seed_knowledge_base
```

The seed script is an upsert, so it can be rerun after knowledge base edits. The Supabase config currently enables seeding from `supabase/seed.sql`, but that file is not present; use the Python seed script unless that configuration is completed.

## Run locally

Start the inbox worker:

```bash
uv run python -m app.poller
```

The poll interval is controlled by `POLL_INTERVAL_SECONDS`. The code default is 60 seconds; `.env.example` sets it to 30 seconds.

Start the dashboard/API in a separate terminal:

```bash
uv run fastapi run app/main.py
```

Open the local API address printed by FastAPI. The dashboard requires `DASHBOARD_USERNAME` and a non-empty `DASHBOARD_PASSWORD` in `.env`. `/health` remains available without login; dashboard API routes require Basic authentication.

Run the golden email evaluations with configured database and model credentials:

```bash
uv run python -m evals.run_evals
```

These evaluations call the live configured models and database-backed knowledge tools. They use model API quota. See [readme_test.md](readme_test.md) for local setup, evaluation commands, and Gmail testing instructions.

## What remains to do

### Before relying on it for real support

- Exercise the complete OAuth, Gmail, database, and model flow in a dedicated test inbox, including duplicate delivery, retries, malformed messages, and provider/API failures.
- Run and refine the golden evaluations against the chosen models; add cases for non-English messages, long threads, HTML-only email, unusual encodings, and safety boundaries.
- Review reply quality and escalation behavior with support staff, and make sure knowledge base policy and product details match current operations.
- Add operational safeguards for rate limits, backoff, stuck `processing` events, concurrent workers, and recovery after a send succeeds but database persistence fails.
- Decide how escalated threads are assigned and closed. Today the label stops further automatic handling while it remains on the thread, but no agent workflow is provided.
- Review data retention, access controls, database backups, and handling of personal data in stored email bodies and model requests. The migration enables row-level security but does not define policies; the app currently connects directly to Postgres.
- Use a long, unique `DASHBOARD_PASSWORD`. The dashboard API uses HTTP Basic authentication and should only be exposed over HTTPS or through an SSH tunnel.

### Deployment work

- Choose an always-on host for the poller. Vercel Functions can host request-driven FastAPI endpoints, but they do not keep the current infinite polling loop alive. The free Hobby cron schedule is also too infrequent for the configured 30-second polling interval.
- Provision production Postgres/Supabase, apply migrations, load the knowledge base, configure TLS and network access, and add suitable database roles and row-level security policies.
- Store OAuth credentials, refresh token, database URL, and model API key in the host's secret manager; do not put secrets in source control or container images.
- Configure Google OAuth consent and production access for the Gmail account, and verify refresh-token validity and required Gmail API permissions.
- Add a deployment pipeline, structured logs, alerting, and monitoring for poller failures and processing latency.
- Test a staged deployment with a non-production mailbox, then document rollback and credential rotation procedures before enabling the live support inbox.

### Docker deployment

The Compose file starts the API and Gmail poller separately from one image. The API is bound to the server's loopback interface; access it with an SSH tunnel:

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f poller
```

The server needs Docker Compose and a private `.env` beside `docker-compose.yml`. For a VPS, expose SSH only to your IP, keep the API port closed to the public internet, and tunnel with `ssh -L 8080:localhost:8080 <deploy-user>@<server-ip>`. Then open `http://localhost:8080` on your computer.

Vercel can deploy the FastAPI app as serverless functions, but it cannot run `docker-compose.yml` or the current persistent poll loop. On Vercel you can host the dashboard/API and use its **Check inbox now** action, but continuous polling still needs an always-on worker. A scheduled Vercel Hobby job is not a substitute for 30-second polling.

For Vercel, import this GitHub repository as a project, keep the project root at the repository root, and add these environment variables in **Project → Settings → Environment Variables**: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN`, `DATABASE_URL`, `DASHBOARD_USERNAME`, `DASHBOARD_PASSWORD`, `CLASSIFIER_MODEL`, `AGENT_MODEL`, and the model provider key. Apply the Supabase migration and seed the knowledge base before opening the dashboard. Deploy and use the generated HTTPS URL. Do not set Vercel's Build Command to Docker Compose; Vercel builds the FastAPI app as a Python Function. Its Hobby functions have a bounded request duration, so `/api/poll` may time out if the inbox contains many messages. The Docker Compose deployment remains the right fit for a continuous Gmail worker.

## Project layout

```text
app/                 Gmail integration, poller, API, database, AI workflow
app/ai/              Classifier, reply agent, structured schemas, deterministic rules
knowledge_base/      Support policies and product reference content
supabase/migrations/ Postgres schema
scripts/             OAuth, Gmail check, and knowledge base seeding helpers
evals/               Golden email cases and evaluation runner
playground/          Manual pipeline example
```
