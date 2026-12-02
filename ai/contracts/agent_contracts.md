# SentinelX AI — Agent Contracts & Integration Specification

**Version:** `v1.1` (aligned with `ai/schemas/outputs.py` and `docs/agents/agent-contracts-v1.md`)  
**Single Source of Truth (Code):** [`ai/schemas/outputs.py`](../schemas/outputs.py)  
**Scope:** Multi-agent I/O contracts for the LangGraph Investigation Orchestrator.

> **Invariant:** If any prose in this document conflicts with `ai/schemas/outputs.py`, **`ai/schemas/outputs.py` is authoritative**. Any schema change requires a PR approved by Mina (AI Architect) and Abdullah (Backend Lead).

---

## 1. Shared Input & Anti-Hallucination Rules

All five agents receive an `AgentInput` (built by the Backend/Orchestrator from persisted `security_events` and `evidence` records, never invented by an LLM):

- **Input Model:** `AgentInput` (`extra="forbid"`, `str_strip_whitespace=True`)
  - `incident_id: Id` (required, `1..64` chars)
  - `events: list[EventContext]` (required; uses backend field names: `id`, `occurred_at`, `event_category`, `rule_id`, `rule_level` `[0..16]`, `rule_description`, `agent_id`, `agent_name`, `src_ip`, `dst_ip`, `username`)
  - `evidence: list[EvidenceItem]` (required; `id`, `event_id`, `evidence_type`, `description`, `artifact_data`)
  - `prior_outputs: dict[str, Any]` (optional, defaults to `{}`; keyed by agent name: `log_analyst`, `correlation_agent`, `threat_hunter`, `incident_analyst`)

### Cross-Agent Validation Rules
1. **Strict Schemas (`extra="forbid"`):** Unknown or renamed fields (e.g., `event_type`, `source_ip`, `timestamp`, `risk`) are rejected with `ValidationError`.
2. **Referential Integrity (`validate_references`):** Every `event_id`, `event_ids`, `timeline_event_ids`, `evidence_ids`, and `supporting_evidence` cited by an agent **must** exist in the input `events` / `evidence` sets. Unknown IDs raise `UnknownReferenceError`.
3. **Confidence Representation:** Normalized `float` in `[0.0, 1.0]` (never `0..100` percentages).
4. **Prompt-Injection Boundary:** Telemetry fields (`username`, `rule_description`, `src_ip`, etc.) are untrusted attacker-controlled data and must be wrapped in `<untrusted_telemetry>...</untrusted_telemetry>` in prompts.
5. **No Automatic Execution:** Agents never execute response actions or mutate Wazuh events.

---

## 2. Agent 1: Log Analyst

- **Responsible Owner:** Anton Hanna
- **Version:** `v1.1`
- **Purpose:** Classify normalized security events into closed `EventCategory` values, extract supporting evidence references, summarize observations, and explicitly report telemetry ambiguities.
- **Input Schema:** `AgentInput` (`incident_id`, `events`, `evidence`, optional `prior_outputs.correlation_agent`)
- **Output Schema:** `LogAnalystOutput`
  - **Required Fields:**
    - `agent`: `Literal["log_analyst"]`
    - `event_classifications`: `list[EventClassification]` (each item requires `event_id: Id`, `classification: EventCategory`, `reason: Text`, `evidence_ids: list[Id]` with `min_length=1`, `confidence: Confidence`)
    - `summary`: `Text` (`1..1000` chars)
    - `uncertainties`: `list[str]` (may be empty `[]`)
  - **Optional Fields:** None at top level (`uncertainties` may be empty list).
- **Validation Rules:**
  - `classification` must be one of the 9 `EventCategory` enum values (`authentication_failure`, `authentication_success`, `privilege_escalation`, `process_execution`, `network_connection`, `file_modification`, `malware_detection`, `policy_violation`, `other`).
  - Every `event_id` and `evidence_ids` entry must exist in `AgentInput`.
  - `evidence_ids` cannot be empty.
- **Evidence Requirements:** At least 1 valid `evidence_id` per `EventClassification`.
- **Confidence Representation:** `float` in `[0.0, 1.0]` per classified event.
- **Error Behavior:**
  - Missing implementation → `AgentNotImplementedError` recorded in state; investigation stops safely (`failed`).
  - Schema or reference validation failure → retry up to configured limit; if still failing, record `ExecutionError`, mark investigation `failed` (or `partial` per orchestrator policy), do not fabricate classifications.

---

## 3. Agent 2: Correlation Engine

- **Responsible Owner:** Ayman (Correlation Engine — deterministic Python component; note: Backend also maintains `apps/api/app/services/correlation_service.py`)
- **Version:** `v1.1`
- **Purpose:** Deterministically group related security events within bounded time windows and explain correlation relationships (`same_source_ip`, `same_username`, `same_agent`, `same_source_and_username`, `ordered_sequence`).
- **Input Schema:** `AgentInput` (with `events`, `evidence`, and `prior_outputs["log_analyst"]`)
- **Output Schema:** `CorrelationOutput`
  - **Required Fields:**
    - `agent`: `Literal["correlation_agent"]`
    - `correlations`: `list[Correlation]` (each item requires `event_ids: list[Id]` with `min_length=2`, `relationship: Relationship`, `time_window_minutes: int` `[1..1440]`, `reason: Text`, `confidence: Confidence`)
    - `candidate_incident`: `bool`
  - **Optional Fields:** None (`correlations` may be `[]` when no multi-event correlation exists).
- **Validation Rules:**
  - Each `Correlation.event_ids` must have `>= 2` valid event IDs from `AgentInput.events`.
  - `relationship` must be in `Relationship` enum.
  - `time_window_minutes` must be `1..1440`.
- **Evidence Requirements:** Every correlated `event_id` must trace to `original_events` / `AgentInput.events`.
- **Confidence Representation:** `float` in `[0.0, 1.0]` per correlation group.
- **Error Behavior:**
  - Missing implementation → `AgentNotImplementedError` recorded in state; execution stops safely (`failed`).
  - If `correlations` is empty and `candidate_incident` is `False` → deterministic routing routes safely to `needs_review` (no fabricated attack hypotheses).
  - Exception / validation failure → recorded in `errors`, execution stops safely.

---

## 4. Agent 3: Threat Hunter

- **Responsible Owner:** Armia Ayman
- **Version:** `v1.1`
- **Purpose:** Form evidence-backed attack hypotheses from correlated events and map observed behaviors to MITRE ATT&CK techniques while explicitly listing missing evidence.
- **Input Schema:** `AgentInput` (with `events`, `evidence`, `prior_outputs["log_analyst"]`, `prior_outputs["correlation_agent"]`)
- **Output Schema:** `ThreatHunterOutput`
  - **Required Fields:**
    - `agent`: `Literal["threat_hunter"]`
    - `hypotheses`: `list[Hypothesis]` (each requires `name: Text`, `techniques: list[Technique]` `min_length=1`, `supporting_evidence: list[Id]` `min_length=1`, `missing_evidence: list[str]`)
    - Each `Technique` requires: `technique_id: MitreId` (`^T\d{4}(\.\d{3})?$`), `technique_name: Text`, `tactic: Text`, `evidence_ids: list[Id]` `min_length=1`, `confidence: Confidence`, `rationale: Text`
  - **Optional Fields:** `hypotheses` may be `[]` if no attack pattern is supported; `missing_evidence` may be `[]`.
- **Validation Rules:**
  - `technique_id` must match MITRE ATT&CK format `T####` or `T####.###`.
  - Every `evidence_ids` and `supporting_evidence` list must have `>= 1` valid `EvidenceItem.id`.
  - Description similarity alone without `evidence_ids` is invalid.
- **Evidence Requirements:** At least 1 valid `evidence_id` per `Technique` and per `Hypothesis`.
- **Confidence Representation:** `float` in `[0.0, 1.0]` per `Technique`.
- **Error Behavior:**
  - Missing implementation → `AgentNotImplementedError` recorded in state; execution stops safely.
  - Schema or reference validation failure → retry up to limit; on persistent failure, record `ExecutionError` and halt safely.

---

## 5. Agent 4: Incident Analyst

- **Responsible Owner:** Ayman (Note: `docs/agents/agent-contracts-v1.md` also lists Mina as reviewer; business logic is owned by Ayman per project assignment)
- **Version:** `v1.1`
- **Purpose:** Synthesize attack hypotheses, correlated events, evidence, and timeline into an incident assessment, advisory severity, evidence sufficiency flag, and explicit limitations.
- **Input Schema:** `AgentInput` (with `events`, `evidence`, `prior_outputs["log_analyst"]`, `prior_outputs["correlation_agent"]`, `prior_outputs["threat_hunter"]`)
- **Output Schema:** `IncidentAnalystOutput`
  - **Required Fields:**
    - `agent`: `Literal["incident_analyst"]`
    - `title`: `str` (`1..255` chars)
    - `severity`: `Severity` (`low | medium | high | critical` — advisory; authoritative numeric risk score comes from deterministic backend `risk_engine`)
    - `confidence`: `Confidence` (`0.0..1.0`)
    - `risk_factors`: `list[str]` (`min_length=1`)
    - `evidence_ids`: `list[Id]` (`min_length=1`)
    - `timeline_event_ids`: `list[Id]` (`min_length=1`)
    - `conclusion`: `Text` (`1..1000` chars)
    - `conclusion_certainty`: `Certainty` (`unknown | possible | probable` — **never** `confirmed`)
    - `evidence_sufficient`: `bool`
    - `limitations`: `list[str]`
  - **Optional Fields:** `limitations` may be `[]`.
- **Validation Rules:**
  - `conclusion_certainty` cannot be `"confirmed"`.
  - `risk_factors`, `evidence_ids`, and `timeline_event_ids` must each have `>= 1` item.
  - All `evidence_ids` and `timeline_event_ids` must exist in `AgentInput`.
- **Evidence Requirements:** At least 1 valid `evidence_id` and 1 valid `timeline_event_id`.
- **Confidence Representation:** `float` in `[0.0, 1.0]`.
- **Error Behavior:**
  - Invalid output or failure → blocks `Response Advisor` from running; routes to failure/review state with error preserved.
  - `evidence_sufficient == False` → deterministic routing sends graph to `Needs Review` instead of `Response Advisor`.

---

## 6. Agent 5: Response Advisor

- **Responsible Owner:** Armia Ayman
- **Version:** `v1.1`
- **Purpose:** Propose prioritized, non-destructive response recommendations grounded in the incident analysis and policy guardrails, always requiring explicit human approval.
- **Input Schema:** `AgentInput` (with `events`, `evidence`, `prior_outputs["incident_analyst"]`, plus earlier `prior_outputs`)
- **Output Schema:** `ResponseAdvisorOutput`
  - **Required Fields:**
    - `agent`: `Literal["response_advisor"]`
    - `recommended_actions`: `list[RecommendedAction]` (each requires `action_type: ActionType`, `description: Text`, `priority: Priority` [`low | medium | high | immediate`], `requires_approval: Literal[True]`, `operational_risk: OperationalRisk` [`low | medium | high`], `reason: Text`)
    - `do_not_execute`: `list[str]`
  - **Optional Fields:** `recommended_actions` may be `[]` if only monitoring is advised.
- **Validation Rules:**
  - `requires_approval` MUST be `True` (`False` is a `ValidationError`).
  - `action_type` must be in `ActionType` (`investigate_account`, `review_login_history`, `create_ticket`, `notify_soc`, `recommend_password_reset`, `recommend_block_ip`, `recommend_isolate_host`).
  - `priority` uses `"immediate"` (not `"critical"`).
  - Field name is `operational_risk` (not `risk`).
- **Evidence Requirements:** Grounded in `IncidentAnalystOutput` and `AgentInput.evidence`.
- **Confidence Representation:** Not separate on `ResponseAdvisorOutput`; inherits incident confidence from `IncidentAnalystOutput`.
- **Error Behavior:**
  - Missing implementation → `AgentNotImplementedError` recorded in state; no actions published.
  - Schema violation (e.g., `requires_approval=False`) → rejected immediately, never routed to execution.
