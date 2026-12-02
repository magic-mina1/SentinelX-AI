# Log Analyst — Technical Documentation

**Owner:** Anton Hanna (Team 2: AI Agents & Investigation Engine)
**Binding contracts:** `ai/schemas/outputs.py` (Agent Contracts v1.1 — the code is the source of truth)
**Files:** `ai/agents/log_analyst.py`, `ai/prompts/log_analyst.md`, `ai/tests/test_log_analyst.py`

---

## 1. Role in the SentinelX-AI pipeline

```
Wazuh alert ─► Backend (normalize + save) ─► Backend (Evidence Builder) ─► Correlation (Python)
        ─► Log Analyst ─► Threat Hunter ─► Incident Analyst ─► Risk Engine (Python)
        ─► Response Advisor ─► [Human Approval] ─► n8n
```

| | |
|---|---|
| **Fed by** | The Backend Evidence Builder (``EvidenceItem[]`` with real DB IDs) and the deterministic Python Correlation engine (``CorrelationOutput`` in ``prior_outputs.correlation_agent``). The Backend assembles one ``AgentInput`` per run. |
| **Produces** | ``LogAnalystOutput`` — one ``EventClassification`` per event with a closed ``EventCategory``, analyst reasoning, cited ``evidence_ids``, and a ``confidence`` float. |
| **Consumed by** | Threat Hunter and Incident Analyst (via ``prior_outputs.log_analyst``). The Backend stores the payload in ``agent_runs.output_payload``; it never overwrites ``security_events.event_category``. |

The Log Analyst is a Tier-2 SOC reviewer: it judges the raw telemetry on technical
merits — the machine ``event_category`` hint is only a starting point.

## 2. Input contract (`AgentInput`, `ai/schemas/inputs.py`)

```json
{
  "investigation_id": "5f0e...",
  "incident_id": "a1b2...",
  "events": [
    {
      "event_id": "5f0e...",
      "external_event_id": "wazuh-...",
      "source": "wazuh",
      "agent_id": "007",
      "agent_name": "web-prod-01",
      "rule_id": "5715",
      "rule_level": 10,
      "rule_description": "sshd: authentication failure",
      "event_category": "authentication_failure",
      "src_ip": "203.0.113.66",
      "dst_ip": "10.0.0.5",
      "username": "root",
      "occurred_at": "2026-11-30T08:00:00Z",
      "raw_payload": {"srcip": "203.0.113.66", "srcuser": "root"},
      "full_log": null,
      "artifact_data": {}
    }
  ],
  "evidence": [
    {
      "evidence_id": "9c1d...",
      "event_id": "5f0e...",
      "evidence_type": "security_event",
      "description": "sshd: authentication failure (rule 5715, level 10)",
      "artifact_data": {"src_ip": "203.0.113.66", "username": "root"},
      "integrity_hash": "sha256:..."
    }
  ],
  "prior_outputs": {
    "correlation_agent": {
      "agent": "correlation_agent",
      "event_groups": [
        {
          "group_id": "grp-ssh-brute",
          "relationship": "same_source_ip",
          "event_ids": ["5f0e..."],
          "summary": "5 failed SSH logins from the same source IP"
        }
      ],
      "candidate_incident_thesis": "Automated SSH brute-force attempt...",
      "confidence": 0.85
    },
    "log_analyst": null,
    "threat_hunter": null,
    "incident_analyst": null
  }
}
```

Field naming follows the Backend exactly (``event_category``, ``src_ip``,
``dst_ip``, ``occurred_at``, ``rule_level`` 0–15, ``artifact_data``). All models
use ``extra="forbid"``: any unexpected field fails validation.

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

Enforced at schema level: closed enums (9 ``EventCategory`` values, etc.),
``agent: Literal["log_analyst"]``, ``confidence`` float in `[0.0, 1.0]`,
non-empty/unique/non-blank ``evidence_ids``, and no extra fields.

## 4. Security guardrails

1. **Prompt-injection sanitization.** Every attacker-controlled field
   (``raw_payload``, ``username``, ``src_ip``, ``dst_ip``,
   ``rule_description``, ``full_log``, ``artifact_data``, and evidence
   ``description``/``artifact_data``) is wrapped in explicit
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

Per invocation: **30-second timeout** (`AGENT_TIMEOUT_SECONDS`, default `30`)
and **maximum 2 retries** (`AGENT_MAX_RETRIES`, default `2`) on transient LLM,
validation, or reference failures — both overridable via constructor or
environment. The LangGraph node `run_log_analyst(state)` never crashes the
pipeline: unrecoverable failures append
`{"agent": "log_analyst", "error": str, "attempt": int}` to `agent_errors` in
`InvestigationState` and return `log_analysis: None`.

## 6. Usage

```python
from ai.agents.log_analyst import LogAnalystAgent
from ai.schemas import AgentInput

agent = LogAnalystAgent(llm=configured_runnable)   # any object with .invoke(prompt)
output = agent.analyze(agent_input)                # LogAnalystOutput, validated + reference-checked
```

As a LangGraph node (orchestrated by Mina's `ai/graph.py`):

```python
from ai.agents.log_analyst import run_log_analyst

graph.add_node("log_analyst", lambda state: run_log_analyst(state, llm=configured_runnable))
```

## 7. Tests

```bash
# from the repository root, with pydantic>=2.9 and pytest>=8.3 installed
python -m pytest ai/tests -q
```

All tests run offline with deterministic fake LLMs (no API keys, no network):
SSH brute-force classification, ambiguous-event → `other` + uncertainties,
malformed-output rejection (`extra="forbid"`, bad enum, out-of-range
confidence, empty evidence IDs, fabricated IDs), prompt-injection defense,
retry/timeout behavior, node graceful failure, and contract-integrity
assertions.

## 8. Mock execution guide (no LLM required)

`test_log_analyst.py` already executes the agent end-to-end against fake LLMs.
To run it manually:

```python
import json
from ai.agents.log_analyst import LogAnalystAgent
from ai.schemas import AgentInput

class FakeLLM:                       # deterministic stand-in for the real provider
    def __init__(self, payload): self._payload = payload
    def invoke(self, prompt): return json.dumps(self._payload)

agent = LogAnalystAgent(llm=FakeLLM({...}))   # payload per section 3
output = agent.analyze(agent_input)           # Pydantic-validated LogAnalystOutput
```

Invalid replies (bad enum, extra fields, fabricated IDs) are retried up to
`AGENT_MAX_RETRIES` and then raise `LogAnalystAgentError` — the node wrapper
converts that into an `agent_errors` entry instead of crashing.
