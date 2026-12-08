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

Migrations create the users table. For a shared database, create a user against
the same `DATABASE_URL` the API uses. Run this from `apps/api` after migrations:

```bash
python -m app.create_user --email qa@example.com --name "QA Viewer" --role viewer
```

The command prompts for a password and refuses to replace an existing
account. Use `analyst` when the tester needs to exercise investigations and
approvals. `database/seed.sql` uses a published demo password and is for
disposable local databases.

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
`workflow_b_approval`, and `workflow_c_lifecycle` (importable exports live in
`automation/workflows/`). Outbound requests include `Authorization: Bearer`,
`X-SentinelX-Webhook-Key`, and an HMAC-SHA256 `X-N8N-Signature` over the raw
request body. Workflows report execution status (`running`/`succeeded`/`failed`)
and `external_reference` back to `POST /api/v1/automation/callback` using the
same `X-N8N-Signature` or secret authentication. With an empty base URL, runs
are recorded in dry-run mode. The approval webhook requires an approved action
for the incident; the lifecycle webhook supports `contained` and `closed`
incidents. See `automation/README.md` for full setup instructions.

Incident detail includes `latest_investigation_id`, which clients can use to
load saved agent runs, evidence, MITRE mappings, and response actions.

## LangGraph investigations

Start the API from the repository root so the `ai` package is importable:

```bash
python -m uvicorn app.main:app --app-dir apps/api --port 8000
```

On Windows with PostgreSQL checkpoints, use the selector event loop required
by Psycopg's async connections:

```powershell
python -m uvicorn app.main:app --app-dir apps/api --port 8000 --loop asyncio:SelectorEventLoop
```

Set `INVESTIGATION_AGENT_REGISTRY` to a trusted `module:factory` on the
server. The factory must return an `ai.interfaces.AgentRegistry` populated
with the agents supplied by the investigation team. To run the five team
agents, use
`INVESTIGATION_AGENT_REGISTRY=app.integrations.production_agent_registry:build_registry`
and optionally provide `LLM_API_KEY` with `LLM_PROVIDER=openai`. With a key,
the Log Analyst sends its investigation context to OpenAI. Without a key,
the team's deterministic Log Analyst uses the event categories already
assigned by ingestion. The other agents run locally. A missing registration
is reported by the graph when it reaches that agent. With the setting empty,
the API runs the existing evidence-only baseline. The registry in
`ai.mocks` is for tests.

The investigation SSE endpoint emits real `agent_started`, `agent_completed`
and `agent_failed` events and stores the validated output of each completed
agent. Evidence references and MITRE mappings are retained in the API.
LangGraph's approval interrupt hands recommendations to the existing
authenticated approval API. Stored decisions and n8n follow-up are handled
by FastAPI. Once all recommendations have a recorded decision, FastAPI
resumes the same LangGraph thread. For PostgreSQL, checkpoints use the direct
`DATABASE_MIGRATION_URL` when configured, with a fallback to `DATABASE_URL`.
The connection role must be able to initialize the LangGraph checkpoint tables.
Local SQLite checkpoints default to `sentinelx_checkpoints.db` and can be moved
with `INVESTIGATION_CHECKPOINT_PATH`. Start a new investigation for legacy runs
paused with the previous in-memory checkpointer.

### SOC references

The production registry selects reviewed defensive notes from the normalized
event categories. In LLM mode it supplies those notes to Log Analyst before
classification. The API stores the selected references in the run's
`input_summary.soc_references` and the Investigation Room links to the sources.
Reference IDs are contextual citations. Evidence IDs still refer to telemetry.

The catalog is versioned in code and retrieval works offline. The text
sent to the LLM is a reviewed selection of defensive notes, and the links
point analysts to the original material. The app does not download or index
whole websites at runtime.

| Source | Context used in investigation |
| --- | --- |
| [Threat Hunter Playbook](https://threathunterplaybook.com/) · [GitHub](https://github.com/OTRF/ThreatHunter-Playbook) | Hypotheses and telemetry requirements |
| [NIST SP 800-61 Rev. 3](https://csrc.nist.gov/pubs/sp/800/61/r3/final) · [Rev. 2 archive PDF](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-61r2.pdf) | Incident triage and response guidance uses Rev. 3 |
| [SigmaHQ](https://github.com/SigmaHQ/sigma) · [Rule documentation](https://sigmahq.io/docs/basics/rules.html) | Log-source fit and false-positive review |
| [Atomic Red Team](https://github.com/redcanaryco/atomic-red-team) | Detection coverage context for relevant endpoint events |
| [MITRE CTI](https://github.com/mitre/cti) · [ATT&CK T1110](https://attack.mitre.org/techniques/T1110/) | Technique vocabulary and authentication context |
| [Awesome Threat Detection and Hunting](https://github.com/0x4D31/awesome-threat-detection) | Reading index for analysts and guidance on corroborating references |
| [Awesome Incident Response](https://github.com/meirwah/awesome-incident-response) | Reading index for evidence collection, triage, and timelines |
