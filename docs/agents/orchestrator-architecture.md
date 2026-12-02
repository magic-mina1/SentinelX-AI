# SentinelX AI — LangGraph Orchestrator Architecture & Integration Guide

**Owner:** Mina Amjad (AI Architect & LangGraph Orchestrator)  
**Contract Version:** `v1.1`  
**Authoritative Schemas:** [`ai/schemas/outputs.py`](../../ai/schemas/outputs.py)  
**Agent Contracts:** [`ai/contracts/agent_contracts.md`](../../ai/contracts/agent_contracts.md)

---

## 1. AI Architecture Overview

SentinelX AI separates **orchestration & contract enforcement** from **agent business logic** and **deterministic backend governance**:

- **FastAPI Backend (`apps/api`)** normalizes Wazuh alerts, persists `security_events` and `evidence`, runs deterministic `risk_engine` scoring, enforces JWT/RBAC, and invokes the orchestrator.
- **LangGraph Orchestrator (`ai/`)** coordinates the 5-stage investigation pipeline using a typed `InvestigationState`, dependency-injected agents (`AgentRegistry`), strict Pydantic + anti-hallucination (`validate_references`) checks after every stage, deterministic conditional routing, and a LangGraph `interrupt()` Human-in-the-Loop (HITL) checkpoint.
- **Teammate Agents (`ai/agents/`)** implement domain logic against `AgentCallable` (`(AgentInput) -> OutputModel | dict`) without modifying orchestration code.

### Key Architectural Invariants
1. **No Autonomous Destructive Actions:** `ResponseAdvisorOutput.recommended_actions` always require `requires_approval=True`. The orchestrator never executes containment actions (`actions_executed` is always `[]`).
2. **Evidence Grounding:** Every agent output is validated with `validate_references()` against input event and evidence IDs.
3. **Immutable Telemetry:** `original_events` is deep-copied at initialization and never mutated by any node.
4. **Prompt-Injection Defense:** Telemetry fields (`username`, `rule_description`, `src_ip`, etc.) are untrusted data and must be wrapped in `<untrusted_telemetry>...</untrusted_telemetry>` inside agent prompts.
5. **No Secrets in State:** API keys, database URLs, and JWT secrets are never stored in `InvestigationState`.

---

## 2. Agent Interaction & LangGraph Execution Flow

```mermaid
flowchart TD
    START([START]) --> VI[validate_input]
    VI -->|empty or invalid input| FF[finalize_failure]
    VI -->|valid events| LA[log_analyst]

    LA -->|failure / missing impl| FF
    LA -->|valid LogAnalystOutput| CA[correlation_agent]

    CA -->|failure / missing impl| FF
    CA -->|no candidate_incident & no groups| NR[needs_review]
    CA -->|correlated groups / candidate| TH[threat_hunter]

    TH -->|failure / missing impl| FF
    TH -->|valid ThreatHunterOutput| IA[incident_analyst]

    IA -->|failure / invalid output| FF
    IA -->|valid IncidentAnalystOutput| EC[evidence_check]

    EC -->|evidence_sufficient == False| NR
    EC -->|evidence_sufficient == True| RA[response_advisor]

    RA -->|failure / missing impl| FF
    RA -->|valid ResponseAdvisorOutput| HA[human_approval - LangGraph interrupt]

    HA -->|decision == approved| PR[publish_result]
    HA -->|decision == rejected| RR[record_rejection]
    HA -->|invalid resume payload| FF

    NR --> END([END])
    PR --> END
    RR --> END
    FF --> END
```

---

## 3. Shared Investigation State (`ai/state.py`)

`InvestigationState` (`TypedDict`) tracks the full investigation lifecycle:

| Field | Written By | Read By | Purpose |
|---|---|---|---|
| `investigation_id`, `incident_id` | Orchestrator init | All nodes & routing | Traceability & thread mapping |
| `original_events` | Orchestrator init (immutable) | Validator, audit | Preserved raw/input events |
| `normalized_events` | Init / `validate_input` | All agent nodes | Validated `EventContext` dicts |
| `evidence_references` | Init / `validate_input` | All agent nodes, `validate_references` | Backend-built `EvidenceItem` catalog |
| `classified_events` | `log_analyst` | Downstream agents, finalizer | Validated `LogAnalystOutput` |
| `correlated_groups` | `correlation_agent` | Routing, downstream agents, finalizer | Validated `CorrelationOutput` |
| `attack_hypotheses` | `threat_hunter` | `incident_analyst`, `response_advisor`, finalizer | Validated `ThreatHunterOutput` |
| `incident_analysis` | `incident_analyst` | `evidence_check`, `response_advisor`, finalizer | Validated `IncidentAnalystOutput` |
| `response_recommendations` | `response_advisor` | `human_approval`, finalizers | Validated `ResponseAdvisorOutput` |
| `investigation_timeline` | Every lifecycle node | `incident_analyst`, finalizer | Chronological audit log |
| `current_stage`, `execution_status` | Active / terminal nodes | Routing, callers | `queued`, `running`, `waiting_approval`, `needs_review`, `completed`, `partial`, `failed`, `rejected` |
| `errors`, `warnings` | Failing / warning nodes | Routing, finalizer | Structured `ExecutionError` / `ExecutionWarning` records |
| `needs_review`, `review_reasons` | `correlation_agent`, `evidence_check`, `needs_review` | Routing, finalizer | Escalation flags for human analysts |
| `human_approval_status`, `human_approval` | `human_approval` | Routing, `publish_result`, `record_rejection` | Explicit `approved` / `rejected` / `pending` record |
| `final_result` | Terminal nodes | Caller / Backend API | `FinalInvestigationResult` bundle |

---

## 4. Conditional Routing (`ai/routing.py`)

All routing functions are pure, deterministic, and unit-tested:
- `route_after_input_validation`: empty or schema-invalid input → `finalize_failure`.
- `route_after_log_analyst`: failure or missing output → `finalize_failure`.
- `route_after_correlation`: failure → `finalize_failure`; `candidate_incident=False` and `correlations=[]` → `needs_review`; otherwise → `threat_hunter`.
- `route_after_threat_hunter`: failure → `finalize_failure`.
- `route_after_incident_analyst`: failure or invalid output → `finalize_failure` (blocks `response_advisor`).
- `route_after_evidence_check`: `evidence_sufficient=False` or `needs_review=True` → `needs_review`; otherwise → `response_advisor`.
- `route_after_response_advisor`: failure → `finalize_failure`.
- `route_after_human_approval`: only `human_approval_status == "approved"` and `human_approval.decision == "approved"` → `publish_result`; `rejected` → `record_rejection`; anything else → `finalize_failure`.

---

## 5. Human-in-the-Loop (HITL) Workflow

1. When `response_advisor` succeeds, `human_approval_node` invokes `langgraph.types.interrupt(...)` with the proposed `recommended_actions` and `do_not_execute` guardrails.
2. Execution pauses cleanly using LangGraph's checkpointer (`MemorySaver` by default; pluggable to Postgres checkpointer in production) and returns `OrchestratorRunResult(interrupted=True, status="waiting_approval", ...)`.
3. To resume, the Backend calls `orchestrator.resume_approval(thread_id=..., decision="approved"|"rejected", approved_by=..., ...)`.
4. **Identity Integration Requirement:** `approved_by` must be populated by the authenticated Backend RBAC layer (Team Beta — Mahrous/Abdullah, `analyst` or `admin` role only). The orchestrator never invents a user identity and never auto-approves on timeout or error.

---

## 6. Agent Integration Guide

Teammates integrate their agents via `AgentRegistry` (`ai/interfaces.py`):

```python
from ai.interfaces import AgentRegistry
from ai.orchestrator import InvestigationOrchestrator

registry = AgentRegistry(
    log_analyst=anton_log_analyst,           # (AgentInput) -> LogAnalystOutput | dict
    correlation_agent=ayman_correlation,     # (AgentInput) -> CorrelationOutput | dict
    threat_hunter=armia_threat_hunter,       # (AgentInput) -> ThreatHunterOutput | dict
    incident_analyst=ayman_incident_analyst, # (AgentInput) -> IncidentAnalystOutput | dict
    response_advisor=armia_response_advisor, # (AgentInput) -> ResponseAdvisorOutput | dict
)

orchestrator = InvestigationOrchestrator(registry=registry)
```

Both synchronous and `async def` agent callables are supported. Missing agents raise `AgentNotImplementedError`, which is captured cleanly in `state["errors"]`.

---

## 7. Environment Variables

From `.env.example`:
- `LLM_TIMEOUT_SECONDS` (default: `30`) — per-node execution timeout in seconds.
- `LLM_MAX_RETRIES` (default: `2`) — bounded retries per node on transient errors.
- `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` — used by individual LLM-backed agents (never stored in `InvestigationState`).

---

## 8. Local Run & Test Instructions

Install AI dependencies:
```bash
pip install -r ai/requirements.txt
```

Run all AI contract and orchestrator tests:
```bash
python -m pytest ai/tests -v
```

---

## 9. Known Limitations & Pending Dependencies

1. **Teammate Agents Pending:** `AgentRegistry()` starts empty until Anton, Ayman, and Armia deliver their agent modules.
2. **Backend Wiring Pending:** `apps/api/app/services/investigation_service.py` currently runs a placeholder loop and needs to invoke `InvestigationOrchestrator` (Backend team).
3. **Checkpointer Persistence:** Local development uses LangGraph `MemorySaver`; production cloud deployment should pass a persistent checkpointer (e.g., PostgreSQL checkpointer) to `InvestigationOrchestrator(..., checkpointer=...)`.
4. **Backend Test Environment:** `apps/api/tests` requires `greenlet` / `sqlalchemy[asyncio]` installed in the active Python environment.

---

## 10. Teammate Handoff Guide

| Owner | Agent / Component | Must Implement | Must Follow Contract |
|---|---|---|---|
| **Anton Hanna** | Log Analyst | `ai/agents/log_analyst.py` (`(AgentInput) -> LogAnalystOutput \| dict`) + `ai/prompts/log_analyst.md` | `AgentInput` & `LogAnalystOutput` in `ai/schemas/outputs.py`; wrap telemetry in `<untrusted_telemetry>`; cite only input `event_id` & `evidence_ids` |
| **Ayman** | Correlation Engine | Deterministic correlation callable `(AgentInput) -> CorrelationOutput \| dict` | `AgentInput` & `CorrelationOutput` in `ai/schemas/outputs.py`; `>=2` event IDs per correlation; `candidate_incident` boolean |
| **Ayman** | Incident Analyst | `(AgentInput) -> IncidentAnalystOutput \| dict` | `AgentInput` & `IncidentAnalystOutput` in `ai/schemas/outputs.py`; `conclusion_certainty` in `{unknown, possible, probable}` (never `confirmed`); accurate `evidence_sufficient` & `limitations` |
| **Armia Ayman** | Threat Hunter | `ai/agents/threat_hunter.py` (`(AgentInput) -> ThreatHunterOutput \| dict`) + `ai/prompts/threat_hunter.md` | `AgentInput` & `ThreatHunterOutput` in `ai/schemas/outputs.py`; valid MITRE `T####(.###)` IDs; non-empty `evidence_ids` & `rationale` |
| **Armia Ayman** | Response Advisor | `ai/agents/response_advisor.py` (`(AgentInput) -> ResponseAdvisorOutput \| dict`) + `ai/prompts/response_advisor.md` | `AgentInput` & `ResponseAdvisorOutput` in `ai/schemas/outputs.py`; `requires_approval=True` always; `operational_risk`; `priority` uses `immediate` |
| **Abdullah (Backend)** | FastAPI Integration | Wire `InvestigationOrchestrator` into `InvestigationService`, pass authenticated `approved_by` on resume | `ai/orchestrator.py` (`start_investigation`, `resume_approval`) & `ai/schemas/outputs.py` |
