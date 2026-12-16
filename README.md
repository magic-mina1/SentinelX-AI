<div align="center">

<img src="docs/assets/sentinelx-hero.svg" alt="SentinelX AI - Autonomous Multi-Agent SOC Platform" width="100%" />

<br/><br/>

[![Status](https://img.shields.io/badge/Implementation-v10%20Complete-10b981?style=for-the-badge&logo=checkmarx&logoColor=white)](docs/architecture/system-architecture.md)
[![Contracts](https://img.shields.io/badge/Agent%20Contracts-v1.1.0%20Frozen-0ea5e9?style=for-the-badge&logo=databricks&logoColor=white)](contracts/agent-contracts.lock.json)
[![Tests](https://img.shields.io/badge/Offline%20Test%20Suite-503%20Passing-22c55e?style=for-the-badge&logo=pytest&logoColor=white)](#verification--testing)
[![Security Policy](https://img.shields.io/badge/Security-Policy%20Active-f59e0b?style=for-the-badge&logo=shield&logoColor=white)](SECURITY.md)

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white)](apps/api)
[![FastAPI](https://img.shields.io/badge/FastAPI-Async%20REST%20%2B%20SSE-009688?style=flat-square&logo=fastapi&logoColor=white)](apps/api)
[![LangGraph](https://img.shields.io/badge/LangGraph-5--Agent%20Orchestrator-1e293b?style=flat-square&logo=langchain&logoColor=white)](ai)
[![React](https://img.shields.io/badge/React%2018-TypeScript%20%2B%20Vite-61DAFB?style=flat-square&logo=react&logoColor=black)](apps/web)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL%20%2F%20SQLite-SQLAlchemy%202.x-4169E1?style=flat-square&logo=postgresql&logoColor=white)](database)
[![n8n](https://img.shields.io/badge/n8n-Incident%20Automation-EA4B71?style=flat-square&logo=n8n&logoColor=white)](automation)

**AI-Powered Security Operations Center (SOC) Investigation & Incident Response Platform**

*Ingests Wazuh telemetry, correlates multi-stage attacks deterministically, orchestrates a 5-agent LangGraph investigation pipeline with MITRE ATT&CK mapping, and enforces Human-in-the-Loop approval before executing n8n response playbooks.*

[Architecture Map](#system--multi-agent-architecture) · [5-Agent Pipeline](#multi-agent-investigation-engine) · [API & Console](#api--soc-analyst-console) · [Quick Start](#quick-start-local-execution) · [Phase 1 Specs](#phase-1-architecture--design-deliverables)

</div>

---

## Executive Overview

**SentinelX AI** bridges the gap between high-volume SIEM alerting and auditable, analyst-governed incident response. Both **Phase 1 (Architecture & Frozen Contracts)** and **Phase 2 (Full-Stack Implementation, Deterministic Security Hardening, Automation & 408 Offline Tests)** are implemented and verified on `develop`.

<div align="center">
  <img src="docs/assets/sentinelx-pipeline.svg" alt="SentinelX AI End-to-End Investigation Pipeline" width="100%" />
</div>

### Core Engineering Capabilities

- **Wazuh SIEM Bridge & Deterministic Correlation:** Ingests alerts via `POST /api/v1/integrations/wazuh/alerts` (`X-Wazuh-API-Key`), normalizes fields, deduplicates repeated events, and groups related telemetry into correlated incidents.
- **Zero-Cost Deterministic Pre-Triage (`ai/`):** Extracts Indicators of Compromise (`ai/ioc_extractor.py`), evaluates built-in Sigma rules (`ai/sigma_pre_triage.py`), compresses repetitive alert bursts (`ai/alert_compressor.py`), and serves repeat triage requests from a thread-safe TTL cache (`ai/triage_cache.py`).
- **Hardened LLM Security Layer (`ai/llm_security.py`):** Blocks Server-Side Request Forgery (SSRF) on custom LLM base URLs, redacts API keys/secrets from logs and error payloads, and sanitizes untrusted telemetry against prompt-injection attacks.
- **5-Agent LangGraph Orchestrator (`ai/`):** Executes specialized agents under frozen **Contracts v1.1.0** with strict reference validation (`validate_references`) so no agent can hallucinate non-existent event or evidence IDs.
- **Human-in-the-Loop (HITL) Governance:** Pauses graph execution at an explicit approval checkpoint (`langgraph.types.interrupt`) before any containment or response action is dispatched to **n8n**.
- **Grounded SOC Assistant with Local Fallback:** Provides RAG-backed guidance from reviewed SOC frameworks (NIST SP 800-61 Rev. 3, MITRE ATT&CK) with an automatic deterministic local summary fallback when no external LLM key is configured.

### v10 Platform Hardening & UI Integration

- **Security controls F-05–F-10:** logout with server-side session revocation (`jti`), global/login/search rate limiting, resumable SSE (`Last-Event-ID` + `partial` on disconnect), trusted-proxy client IP resolution, OpenAPI/docs disabled in production, and CSP / Permissions-Policy / `no-store` headers.
- **Real telemetry & operations:** live posture and events-per-second from `/api/v1/telemetry/status`, notification center with per-user preferences, and global search across incidents, events, investigations, and MITRE techniques.
- **MAS + Phase 6 agents:** four-agent Anthropic MAS (`/api/v1/mas/status`, `/api/v1/mas/analyze`, `/api/v1/mas/runs`) and five LLM-backed investigation agents with `<untrusted_telemetry>` wrapping, citation validation, and explicit `ENABLE_DEV_FALLBACK` gating.
- **Frontend integration:** single DeepSeek-style sidebar swap toggle with persisted state, live header telemetry, notifications bell/page, fully wired Settings tabs, `/mas` analysis page, and responsive mobile drawer.
- **Accessibility:** WCAG AA contrast for muted text — dark theme ratios 6.99 / 6.43 / 6.64 and light theme 6.92 / 7.58 / 7.24.
- **Verification:** 503 offline tests, `ruff` clean, `tsc --noEmit` and `npm run build` green, plus Playwright desktop (19/19) and mobile (4/4) checks.

---

## System & Multi-Agent Architecture

```mermaid
flowchart LR
    subgraph SIEM["1. Telemetry & Ingestion"]
        Wazuh["Wazuh SIEM / Bridge<br/>apps/wazuh-bridge"] -->|"X-Wazuh-API-Key"| Ingest["FastAPI Ingest & Correlation<br/>/api/v1/integrations/wazuh/alerts"]
    end

    subgraph PreTriage["2. Deterministic Pre-Triage & Hardening"]
        Ingest --> Guard["Prompt-Injection & SSRF Guard<br/>ai/llm_security.py"]
        Guard --> Extract["IOC Extractor + Sigma Pre-Triage<br/>ai/ioc_extractor.py · ai/sigma_pre_triage.py"]
        Extract --> Cache["Burst Compressor + TTL Cache<br/>ai/alert_compressor.py · ai/triage_cache.py"]
    end

    subgraph Agents["3. LangGraph 5-Agent Investigation Engine"]
        Cache --> LA["Log Analyst Agent<br/>Event Classification & Evidence"]
        LA --> CA["Correlation Agent<br/>Cross-Event Attack Chains"]
        CA --> TH["Threat Hunter Agent<br/>Hypothesis & MITRE TTPs"]
        TH --> IA["Incident Analyst Agent<br/>Root Cause & Risk Synthesis"]
        IA --> RA["Response Advisor Agent<br/>Containment Playbook Proposal"]
    end

    subgraph Governance["4. Governance, Persistence & Response"]
        RA --> HITL{"Human-in-the-Loop Gate<br/>POST /incidents/:id/approve"}
        HITL -->|"Approved"| N8N["n8n Cloud / Self-Hosted<br/>Workflows A · B · C"]
        HITL -->|"Rejected / Audit"| DB[("PostgreSQL / SQLite<br/>State & AuditLog")]
        N8N --> DB
    end

    subgraph UI["5. SOC Analyst Console"]
        DB <-->|"REST + Live SSE Stream"| Web["React 18 + TypeScript + Vite<br/>Overview · Investigation Room · Reports"]
        DB <--> Assistant["SOC Assistant Chat<br/>RAG + Deterministic Fallback"]
        Assistant <--> Web
    end
```

### Investigation & HITL Execution Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Analyst as SOC Analyst (Web UI)
    participant API as FastAPI Backend (/api/v1)
    participant Graph as LangGraph Orchestrator
    participant DB as Checkpoint & Audit DB
    participant N8N as n8n Automation Engine

    Analyst->>API: POST /api/v1/incidents/{id}/investigate
    API->>Graph: Start investigation with correlated events
    API-->>Analyst: Stream live node progress via SSE (/investigations/{id}/stream)
    Graph->>Graph: Run Log Analyst -> Correlation -> Threat Hunter -> Incident Analyst -> Response Advisor
    Graph->>DB: Persist evidence, MITRE ATT&CK techniques & proposed actions
    Graph-->>API: Interrupt at HITL approval checkpoint (no auto-execution)
    API-->>Analyst: Present evidence-backed report & pending response actions
    Analyst->>API: POST /api/v1/incidents/{id}/approve (decision: approved)
    API->>DB: Record RBAC-verified AuditLog entry
    API->>N8N: Trigger Workflow B (idempotent approval execution)
    N8N-->>API: Return automation execution status
    API-->>Analyst: Update timeline & incident posture
```

### Repository Layout

```text
SentinelX-AI/
├── ai/                        # LangGraph multi-agent engine, pre-triage, security & conformance tests
│   ├── agents/                # Log Analyst, Correlation, Threat Hunter, Incident Analyst, Response Advisor
│   ├── schemas/               # Strict Pydantic v2 output schemas & cross-reference validators
│   └── tests/                 # Deterministic offline scenarios & contract conformance suite
├── apps/
│   ├── api/                   # FastAPI async backend, RBAC JWT auth, SSE streaming, RAG assistant & Alembic
│   ├── web/                   # React 18 + TypeScript + Tailwind CSS + Recharts SOC Analyst Console
│   └── wazuh-bridge/          # Wazuh alert collector & deduplicating ingestion bridge
├── automation/
│   └── workflows/             # n8n JSON playbooks (workflow_a_triage, workflow_b_approval, workflow_c_lifecycle)
├── contracts/                 # Frozen Agent Contracts v1.1.0 lockfile
├── database/                  # PostgreSQL / SQLite relational schema & migrations
├── docs/                      # Architecture diagrams, ERD, API contracts, security & deployment guides
└── scripts/                   # validate_repo.py, contracts_lock.py, llm_smoke_test.py
```

---

## Multi-Agent Investigation Engine

| Stage | Agent | Responsibility | Key Guardrails |
| :--- | :--- | :--- | :--- |
| **01** | **Log Analyst** | Classifies normalized Wazuh events, extracts structured evidence, and flags anomalies | IOC/Sigma pre-triage, burst compression, TTL cache, prompt-injection severity floor |
| **02** | **Correlation Agent** | Links temporal, host, user, and network relationships across correlated alerts | Strict event ID reference validation (`validate_references`) |
| **03** | **Threat Hunter** | Forms adversarial hypotheses and maps activity to **MITRE ATT&CK** tactics/techniques | Evidence-grounded TTP scoring (`T1110`, `T1078`, `T1059`, etc.) |
| **04** | **Incident Analyst** | Synthesizes root cause, blast radius, impact narrative, and calibrated risk score | Deterministic fallback & bounded confidence scoring |
| **05** | **Response Advisor** | Proposes prioritized containment and remediation actions for analyst sign-off | Pauses at LangGraph `interrupt`; never auto-executes without RBAC approval |

---

## API & SOC Analyst Console

### Core REST & SSE Endpoints (`/api/v1`)

| Method & Endpoint | Auth / Guard | Purpose |
| :--- | :--- | :--- |
| `POST /auth/login` · `GET /auth/me` | Public / JWT Bearer | Authenticates SOC users and resolves RBAC profile (`admin`, `analyst`, `viewer`) |
| `POST /integrations/wazuh/alerts` | `X-Wazuh-API-Key` | Ingests Wazuh telemetry, normalizes fields, deduplicates, and correlates incidents |
| `GET /incidents` · `POST /incidents/{id}/investigate` | JWT (`admin`, `analyst`) | Lists correlated incidents and launches the 5-agent LangGraph investigation |
| `POST /incidents/{id}/approve` · `POST /incidents/{id}/close` | JWT (`admin`, `analyst`) | Enforces HITL action approval/rejection, records `AuditLog`, and triggers n8n |
| `GET /investigations/{id}/stream` | JWT (`admin`, `analyst`, `viewer`) | Streams real-time LangGraph node execution progress via Server-Sent Events (SSE) |
| `POST /assistant/chat` | JWT Bearer | Grounded SOC assistant with reviewed framework citations and local deterministic fallback |
| `GET /reports/incident-trend` · `GET /reports/threat-sources` · `GET /reports/export` | JWT Bearer | Serves executive incident trends, top threat sources, and monthly JSON exports |

### Web Console Views (`apps/web`)

| View | Key Capabilities |
| :--- | :--- |
| **SOC Overview** | Live incident posture, severity distribution, recent alerts, and triage KPIs |
| **Investigation Room** | Real-time SSE execution trace, evidence explorer, MITRE ATT&CK mapping, and HITL approval drawer |
| **Reports & Analytics** | Interactive SVG incident trend charts, threat source breakdowns, and exportable reports |
| **SOC Assistant Bar** | Context-aware investigation Q&A backed by reviewed SOC references and deterministic local fallback |

---

## Quick Start (Local Execution)

Backend runs on **http://127.0.0.1:8000** and the web console runs on **http://127.0.0.1:5173** (Vite proxies `/api` to the backend).

> **MAS note:** live multi-agent analysis requires `ANTHROPIC_API_KEY` in the root `.env`. Without it, `/api/v1/mas/status` reports `configured=false` and live analysis is unavailable; the rest of the platform still runs.

### 1. Start the FastAPI Backend
```bash
cd apps/api
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Start the React SOC Console
```bash
cd apps/web
npm install
npm run dev
```

---

## Verification & Testing

Run repository structure checks, frozen contract verification, and the full 503-test offline suite (zero external API keys or network calls required):

```bash
python scripts/validate_repo.py
python scripts/contracts_lock.py check --base origin/develop
python -m pytest ai/tests apps/api/tests -q
```

---

## Phase 1 Architecture & Design Deliverables

| Deliverable | Location | Scope |
| :--- | :--- | :--- |
| **System Architecture** | [`docs/architecture/system-architecture.md`](docs/architecture/system-architecture.md) | End-to-end component topology, trust boundaries, and data flows |
| **API Contracts** | [`docs/api/api-contracts.md`](docs/api/api-contracts.md) | REST/SSE schemas, auth headers, error envelopes, and status codes |
| **Frozen Agent Contracts** | [`contracts/agent-contracts.lock.json`](contracts/agent-contracts.lock.json) | Immutable `v1.1.0` inter-agent input/output schema lockfile |
| **n8n Automation Specs** | [`docs/architecture/n8n-workflows.md`](docs/architecture/n8n-workflows.md) | Idempotent triage, HITL approval, and incident closure playbooks |
| **Security Policy** | [`SECURITY.md`](SECURITY.md) | Vulnerability reporting, secret hygiene, and HITL execution guarantees |
