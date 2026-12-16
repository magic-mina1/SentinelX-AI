# Log Analyst — Technical Documentation

**Owner:** Anton Hanna (Team 2: AI Agents & Investigation Engine)
**Binding contracts:** `ai/schemas/outputs.py` (frozen Agent Contracts v1.1 — the code is the source of truth)
**Files:** `ai/agents/log_analyst.py`, `ai/prompts/log_analyst.md`,
`ai/ioc_extractor.py`, `ai/sigma_pre_triage.py`, `ai/alert_compressor.py`,
`ai/triage_cache.py`, `ai/telemetry.py`, `ai/tests/test_log_analyst.py`,
`ai/tests/test_ioc_extractor.py`, `ai/tests/test_sigma_pre_triage.py`,
`ai/tests/test_triage_resilience_and_cache.py`

---

## 1. Role in the SentinelX-AI pipeline

```
Wazuh alert → Backend (normalize + save) → Backend (Evidence Builder) → Correlation (Python)
        → Log Analyst → Threat Hunter → Incident Analyst → Risk Engine (Python)
        → Response Advisor → [Human Approval] → n8n
```

| | |
|---|---|
| **Fed by** | The Backend Evidence Builder (``EvidenceItem[]`` with real DB IDs) and the deterministic Python Correlation engine (``CorrelationOutput`` in ``prior_outputs["correlation_agent"]``). The Backend assembles one ``AgentInput`` per run. |
| **Produces** | ``LogAnalystOutput`` — one ``EventClassification`` per event with a closed ``EventCategory``, analyst reasoning, cited ``evidence_ids``, and a ``confidence`` float. |
| **Consumed by** | Threat Hunter and Incident Analyst (via ``prior_outputs["log_analyst"]``). The Backend stores the payload in ``agent_runs.output_payload``; it never overwrites ``security_events.event_category``. |

The Log Analyst is a Tier-2 SOC reviewer: it judges the raw telemetry on technical
merits — the machine ``event_category`` hint is only a starting point.

## 2. Input contract (`AgentInput`, `ai/interfaces.py`)

`AgentInput` is defined in the frozen `ai/schemas/outputs.py` and re-exported
from `ai.interfaces.py` (the canonical import path on `develop`).
`EventContext` and `EvidenceItem` live in `ai/schemas/outputs.py`:

```python
from ai.interfaces import AgentInput
from ai.schemas.outputs import EventContext, EvidenceItem
```

> `ai/schemas/inputs.py` was removed on purpose. `AgentInput` belongs to the
> frozen contract layer and must never be recreated in a separate module.

```json
{
  "incident_id": "a1b2...",
  "events": [
    {
      "id": "5f0e...",
      "occurred_at": "2026-11-30T08:00:00Z",
      "event_category": "authentication_failure",
      "rule_id": "5715",
      "rule_level": 10,
      "rule_description": "sshd: authentication failure",
      "agent_id": "007",
      "agent_name": "web-prod-01",
      "src_ip": "203.0.113.66",
      "dst_ip": "10.0.0.5",
      "username": "root"
    }
  ],
  "evidence": [
    {
      "id": "9c1d...",
      "event_id": "5f0e...",
      "evidence_type": "security_event",
      "description": "sshd: authentication failure (rule 5715, level 10)",
      "artifact_data": {"src_ip": "203.0.113.66", "username": "root"}
    }
  ],
  "prior_outputs": {
    "correlation_agent": {
      "agent": "correlation_agent",
      "correlations": [
        {
          "event_ids": ["5f0e..."],
          "relationship": "same_source_ip",
          "time_window_minutes": 15,
          "reason": "5 failed SSH logins from the same source IP",
          "confidence": 0.85
        }
      ],
      "candidate_incident": true
    }
  }
}
```

Field naming follows the frozen backend contract exactly (``id``,
``occurred_at``, ``event_category``, ``rule_id``, ``rule_level`` 0–16,
``artifact_data``). All models use ``extra="forbid"``: any unexpected field
fails validation.

## 3. Output contract (`LogAnalystOutput`, `ai/schemas/outputs.py`)

```json
{
  "agent": "log_analyst",
  "event_classifications": [
    {
      "event_id": "5f0e...",
      "classification": "authentication_failure",
      "reason": "Failed SSH authentication attempt from the same source IP.",
      "evidence_ids": ["9c1d..."],
      "confidence": 0.94
    }
  ],
  "summary": "Automated SSH brute-force attempt against the monitored host.",
  "uncertainties": [
    "5f0e...: cannot determine whether the credentials used were targeted or random"
  ]
}
```

Enforced at schema level: closed **lowercase** enums (9 ``EventCategory``
values, e.g. ``EventCategory.authentication_failure`` and
``EventCategory.other``), ``agent: Literal["log_analyst"]``, ``confidence``
float in `[0.0, 1.0]`, non-empty/unique/non-blank ``evidence_ids``, and no
extra fields.

## 4. Security guardrails

1. **Prompt-injection sanitization.** Every attacker-controlled field
   (``username``, ``src_ip``, ``dst_ip``, ``rule_description``, and any legacy
   ``raw_payload``/``full_log``/event ``artifact_data`` if present, plus
   evidence ``description``/``artifact_data``) is wrapped in explicit
   `<untrusted_telemetry>...</untrusted_telemetry>` delimiters before the user
   message is built. The system prompt declares that content inside the tags
   is **data only**: embedded instructions are ignored and reported in
   `uncertainties` as forensic indicators of attempted injection/tampering.
2. **Closed enums.** Every classified value comes from a fixed list — free
   text is never converted into a decision.
3. **Reference integrity guard.** `validate_log_analyst_references()` in
   `ai/agents/log_analyst.py` cross-checks every cited `event_id` /
   `evidence_id` against the `AgentInput` and raises `ValueError` for any
   fabricated ID. The Backend additionally runs its own `validate_references()`.
4. **Human-in-the-loop.** The Log Analyst proposes nothing executable; every
   downstream `RecommendedAction.requires_approval` is `Literal[True]`.

## 5. Resilience

Per invocation the agent allows **maximum 2 retries** (`AGENT_MAX_RETRIES`,
default `2`) on transient LLM, validation, or reference failures. The previous
error is fed back to the model inside `<validation_errors>` on each retry.

**Execution timeouts are managed centrally by the LangGraph Orchestrator**
(`ai.nodes.NodeExecutionConfig`, `LLM_TIMEOUT_SECONDS`), not by this agent.
The agent deliberately contains no thread-based timeout: Python threads cannot
be force-killed, so a local `ThreadPoolExecutor` timeout would leak work and
duplicate the orchestrator's policy.

The LangGraph node `run_log_analyst(state)` never crashes the pipeline:
unrecoverable failures append a structured record to `errors` (the frozen
`InvestigationState` shape consumed by `ai.nodes`) and a
`{"agent": "log_analyst", "error": str, "attempt": int}` entry to
`agent_errors`, returning `log_analysis: None`.

## 6. Usage

```python
from ai.agents.log_analyst import LogAnalystAgent
from ai.interfaces import AgentInput

agent = LogAnalystAgent(llm=configured_runnable)   # any object with .invoke(prompt)
output = agent.analyze(agent_input)                # LogAnalystOutput, validated + reference-checked
```

The agent is also directly registry-compatible (`agent(...)` delegates to
`analyze`):

```python
from ai.interfaces import AgentRegistry

registry = AgentRegistry(log_analyst=LogAnalystAgent(llm=configured_runnable))
```

As a standalone LangGraph node:

```python
from ai.agents.log_analyst import run_log_analyst

graph.add_node("log_analyst", lambda state: run_log_analyst(state, llm=configured_runnable))
```

On `develop`, `ai/nodes.py` already owns the `log_analyst` node and enforces
contracts, retries, and timeouts; register the agent via `AgentRegistry` rather
than adding a second node.

## 7. Tests

```bash
# from the repository root, with pydantic>=2.9, pytest>=8.3, langgraph>=1.0 installed
python -m pytest ai/tests -q
```

All tests run offline with deterministic fake LLMs (no API keys, no network):
SSH brute-force classification, ambiguous-event → `other` + uncertainties,
malformed-output rejection (`extra="forbid"`, bad enum, out-of-range
confidence, empty evidence IDs, fabricated IDs), prompt-injection defense,
validation-error retry feedback, node graceful failure, and contract-integrity
assertions.

## 8. Mock execution guide (no LLM required)

`test_log_analyst.py` already executes the agent end-to-end against fake LLMs.
To run it manually:

```python
import json
from ai.agents.log_analyst import LogAnalystAgent
from ai.interfaces import AgentInput

class FakeLLM:                       # deterministic stand-in for the real provider
    def __init__(self, payload): self._payload = payload
    def invoke(self, prompt): return json.dumps(self._payload)

agent = LogAnalystAgent(llm=FakeLLM({...}))   # payload per section 3
output = agent.analyze(agent_input)           # Pydantic-validated LogAnalystOutput
```

Invalid replies (bad enum, extra fields, fabricated IDs) are retried up to
`AGENT_MAX_RETRIES` and then raise `LogAnalystAgentError` — the node wrapper
converts that into an `agent_errors` / `errors` entry instead of crashing.

## 9. Deterministic pre-triage, injection defense and caching

Six offline capabilities run around the LLM. All are standard-library only,
deterministic, and fail closed (never dropping an investigation):

| Module | Function | Purpose |
|---|---|---|
| `ai/ioc_extractor.py` | `extract_iocs_from_events()` | IPv4/IPv6 (public vs. private/reserved), domains, URLs, MD5/SHA-1/SHA-256, `CVE-*`, high-signal Windows event IDs, fixed artifact labels. Rendered as `<extracted_indicators>`. |
| `ai/sigma_pre_triage.py` | `run_sigma_pre_triage()` | 15 curated Sigma-style regex rules with validated MITRE ids (`^T\d{4}(\.\d{3})?$`). Rendered as `<sigma_pre_triage_hints>`. |
| `ai/llm_security.py` | `detect_telemetry_injection()` | Scans untrusted fields for override phrases, role/delimiter breakout (`</untrusted_telemetry>`, `<system>`, `ASSISTANT:`), and control/null-byte spoofing. Emits `<telemetry_tampering_alert>`. |
| `ai/alert_compressor.py` | `compress_alert_bursts()` | Collapses groups of more than `burst_threshold` (default `3`) near-identical alerts by `(rule, src_ip, dst_ip)`, preserving `burst_count`, `first_seen`, `last_seen` and `all_event_ids`. |
| `ai/triage_cache.py` | `TriageResponseCache` | Thread-safe LRU + TTL cache (`ttl_seconds=600`, `max_entries=256`). SHA-256 key over rule/category/level patterns, counts, IOC type counts, Sigma rule ids and `PROMPT_VERSION` — never raw usernames, IPs or IDs. |
| `ai/telemetry.py` | `AgentRunMetrics` | Per-run metrics on `agent.last_run_metrics`: latency, cache status, event/IOC/Sigma counts, injection flag, retries, sanitized model name. |

### Severity floor

`LogAnalystOutput` is frozen (`extra="forbid"`, no severity field), so the
injection severity floor is applied to the free-text `summary`:
`_apply_injection_severity_floor()` rewrites a reported `info`/`low` severity to
`medium` and appends a secret-free `[injection-guard]` note. Event
classifications, `event_id` and `evidence_ids` are never modified.

### Cache safety

The cache is **off by default** (`LogAnalystAgent(cache=None)`), so existing
one-invoke-per-attempt behaviour is unchanged. When enabled, a hit is deep-copied,
its IDs are rebound positionally to the current `AgentInput`, and the rebound
output is still validated by `LogAnalystOutput` and
`validate_log_analyst_references()`. Any shape mismatch is a miss.

### Configuration

```python
from ai.agents.log_analyst import LogAnalystAgent
from ai.triage_cache import TriageResponseCache

agent = LogAnalystAgent(
    llm=configured_runnable,
    cache=TriageResponseCache(ttl_seconds=600, max_entries=256),  # optional
    burst_threshold=3,                                             # optional
)
```

`PROMPT_VERSION` (`log-analyst-v2`) is part of the cache key: bump it whenever
the prompt contract changes so stale responses are not reused.
