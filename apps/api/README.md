# SentinelX AI — FastAPI Backend (`apps/api`)

## Quick Start (Local Development)

```bash
cd apps/api
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

## Database Migrations (Neon PostgreSQL / Local)

```bash
# Set DATABASE_URL in root .env (see .env.example)
alembic upgrade head
```

For Neon, use an asyncpg URL (`postgresql+asyncpg://…?ssl=require`).
Set `DATABASE_MIGRATION_URL` to the direct endpoint when `DATABASE_URL`
uses the pooled endpoint. Shell environment variables override the root
and API-local `.env` files. On staging and production, configure dedicated
JWT and Wazuh secrets of at least 32 characters. A configured n8n endpoint
also requires HTTPS and a dedicated webhook secret.

Seed demo users (`admin@sentinelx.local`, `analyst@sentinelx.local`, `viewer@sentinelx.local` — password `SentinelX123!`) using `database/seed.sql`.

## Run API Server & Swagger Docs

```bash
uvicorn app.main:app --reload --port 8000
```

- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/api/v1/openapi.json`
- Health Check: `GET http://localhost:8000/api/v1/health`

## Run Tests

```bash
pytest -v
```

## n8n webhook integration

Configure the three production webhook paths as `workflow_a_triage`,
`workflow_b_approval`, and `workflow_c_lifecycle`. For n8n Webhook Header
Auth, use `X-SentinelX-Webhook-Key` with the value of `N8N_WEBHOOK_SECRET`.
The existing `X-N8N-Signature` signs the raw request body with HMAC-SHA256.
Workflows can return `{"execution_id":"…"}` to populate the run's
`external_reference`. With an empty base URL, runs are recorded in dry-run mode.
The approval webhook requires an approved action for the incident. The
lifecycle webhook requires a closed incident.

Incident detail includes `latest_investigation_id`, which clients can use to
load saved agent runs, evidence, MITRE mappings, and response actions.

## LangGraph investigations

Start the API from the repository root so the `ai` package is importable:

```bash
python -m uvicorn app.main:app --app-dir apps/api --port 8000
```

Set `INVESTIGATION_AGENT_REGISTRY` to a trusted `module:factory` on the
server. The factory must return an `ai.interfaces.AgentRegistry`. Use
`ai.agents:build_registry` to run the five real agents (Log Analyst,
Correlation Agent, Threat Hunter, Incident Analyst, Response Advisor).
Without an LLM the Log Analyst runs its deterministic fallback; the other
four agents are deterministic. A missing registration is reported by the
graph when it reaches that agent. With the setting empty, the API runs the
existing evidence-only baseline. The registry in `ai.mocks` is for tests;
`tests/test_real_agent_registry.py` covers the real registry end to end.

The investigation SSE endpoint emits real `agent_started`, `agent_completed`
and `agent_failed` events and stores the validated output of each completed
agent. Evidence references and MITRE mappings are retained in the API.
LangGraph's approval interrupt hands recommendations to the existing
authenticated approval API. Stored decisions and n8n follow-up are handled
by FastAPI. After every proposed action is decided, the paused graph is resumed and
the investigation completes. The checkpointer is in-memory (`MemorySaver`),
so only the same API process can resume a paused graph; a restart or a
second worker loses it until a Postgres checkpointer is added.
