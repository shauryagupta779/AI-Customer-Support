# AI Customer Support

An email support assistant for Harbor & Pine, a home and outdoor store that sells through Amazon. It polls a Gmail inbox, classifies each new message, answers questions covered by a product and policy knowledge base, and hands sensitive or unsupported cases to a human colleague.

The application is an early backend prototype. It has a Gmail polling worker and a small FastAPI health endpoint. It does not include a customer support dashboard or a deployed service configuration.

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
- AI classification and structured reply generation using configurable Pydantic AI models. The checked-in defaults use Anthropic models.
- Human-escalation rules for refund requests, order-status questions, angry or abusive messages, requests for a person, safety concerns, legal threats, attachments, prompt injection, and unsupported topics.
- Knowledge base content covering brand voice, escalation rules, paddle boards, shelving, returns and warranty, and shipping.
- Deterministic next-step rules for reported product issues, including paddle-board valve checks and shelving part details.
- Postgres schema and migration for events, tickets, messages, and knowledge base entries, with a script to load the Markdown knowledge base.
- A FastAPI `GET /health` endpoint.
- A set of 18 golden email evaluation cases and a command-line evaluation runner.
- Helper scripts for Gmail OAuth setup, a Gmail connectivity/send check, and trying the decision pipeline.

## Requirements

- Python 3.13
- [uv](https://docs.astral.sh/uv/)
- A Gmail account and Google Cloud OAuth client with the Gmail API enabled
- A Postgres database; the repository includes a Supabase local configuration and SQL migration
- An Anthropic API key, or credentials and a compatible model provider for the configured Pydantic AI models

## Local setup

Install dependencies and create a local environment file:

```bash
uv sync
cp .env.example .env
```

Fill in `.env` with the Google OAuth client ID and secret, a Gmail refresh token, the Postgres connection string, and the Anthropic API key. Keep `.env` and `credentials.json` private; both are ignored by Git.

To obtain a refresh token, create/download an OAuth client JSON file named `credentials.json` in the repository root, enable the Gmail API in its Google Cloud project, then run:

```bash
uv run python scripts/get_refresh_token.py
```

Copy the printed client ID, client secret, and refresh token values into `.env`. The OAuth scope is `gmail.modify`, which permits the app to read and label mail and send replies. Use a test mailbox before connecting an operational support inbox.

Apply `supabase/migrations/20261217135505_create_tables.sql` to your Postgres database. Set `DATABASE_URL` in `.env` to a connection string that can reach that database, then load or refresh the Markdown knowledge base:

```bash
uv run python scripts/seed_knowledge_base.py
```

The seed script is an upsert, so it can be rerun after knowledge base edits. The Supabase config currently enables seeding from `supabase/seed.sql`, but that file is not present; use the Python seed script unless that configuration is completed.

## Run locally

Start the inbox worker:

```bash
uv run python -m app.poller
```

The poll interval is controlled by `POLL_INTERVAL_SECONDS`. The code default is 60 seconds; `.env.example` sets it to 30 seconds.

Start the health API in a separate terminal:

```bash
uv run fastapi run app/main.py
```

Check `GET /health` on the API's local address. The API currently exposes only this health check; it is not a ticket management API.

Run the golden email evaluations with configured database and model credentials:

```bash
uv run python -m evals.run_evals
```

These evaluations call the live configured models and database-backed knowledge tools. They may incur model API costs. The checked-in cases and runner are implemented; no claim is made here that they have been run successfully in a deployed environment.

## What remains to do

### Before relying on it for real support

- Exercise the complete OAuth, Gmail, database, and model flow in a dedicated test inbox, including duplicate delivery, retries, malformed messages, and provider/API failures.
- Run and refine the golden evaluations against the chosen models; add cases for non-English messages, long threads, HTML-only email, unusual encodings, and safety boundaries.
- Review reply quality and escalation behavior with support staff, and make sure knowledge base policy and product details match current operations.
- Add operational safeguards for rate limits, backoff, stuck `processing` events, concurrent workers, and recovery after a send succeeds but database persistence fails.
- Decide how escalated threads are assigned and closed. Today the label stops further automatic handling while it remains on the thread, but no agent workflow is provided.
- Review data retention, access controls, database backups, and handling of personal data in stored email bodies and model requests. The migration enables row-level security but does not define policies; the app currently connects directly to Postgres.
- Reconcile configuration gaps: `DASHBOARD_USERNAME` and `DASHBOARD_PASSWORD` are present in settings/example configuration, but no dashboard or authenticated application routes exist.

### Deployment work

- Choose a host for the long-running poller and a host/process for the FastAPI health endpoint, or decide whether the health endpoint should be deployed at all. They are separate processes today.
- Provision production Postgres/Supabase, apply migrations, load the knowledge base, configure TLS and network access, and add suitable database roles and row-level security policies.
- Store OAuth credentials, refresh token, database URL, and model API key in the host's secret manager; do not put secrets in source control or container images.
- Configure Google OAuth consent and production access for the Gmail account, and verify refresh-token validity and required Gmail API permissions.
- Add a production process/container definition, dependency/build workflow, deployment pipeline, restart policy, health checks, structured logs, alerting, and monitoring for poller failures and processing latency.
- Test a staged deployment with a non-production mailbox, then document rollback and credential rotation procedures before enabling the live support inbox.
- Add deployment instructions and environment-specific configuration once a hosting platform and deployment topology are selected.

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
