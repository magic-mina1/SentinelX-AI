"""Log Analyst agent: deterministic wrapper around an LLM classifier.

Execution model (frozen Agent Contracts v1.1 on ``develop``):

* **Canonical contracts** — inputs come from :mod:`ai.interfaces`
  (``AgentInput`` / ``EventContext`` / ``EvidenceItem``) and outputs from the
  frozen :mod:`ai.schemas.outputs` (``LogAnalystOutput`` / ``EventCategory``).
  Enum members are **lowercase** (``EventCategory.authentication_failure``).
* **Prompt-injection sanitization** — every attacker-controlled telemetry field
  is wrapped in explicit ``<untrusted_telemetry>...</untrusted_telemetry>``
  delimiters before the user message is built.
* **Structured output** — the LLM reply is parsed to JSON and validated with
  the strict ``LogAnalystOutput`` schema (``extra="forbid"``, closed enums).
* **Reference integrity guard** — every cited ``event_id`` / ``evidence_id`` is
  cross-checked against the ``AgentInput``; fabricated IDs raise.
* **Resilience** — up to ``max_retries`` (default ``2``) retries on transient
  LLM / validation / reference failures, feeding the previous error back to the
  model. Execution timeouts are **not** handled here: they are enforced
  centrally by the LangGraph Orchestrator (``ai.nodes.NodeExecutionConfig``),
  because Python threads cannot be force-killed on timeout.

The LLM client is injected (``llm`` parameter): any object exposing
``invoke(prompt: str) -> Any`` works — the project's configured LangChain
runnable in production, deterministic fake LLMs in CI tests (no API keys, no
network). The package has no hard dependency on LangChain/LangGraph.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from pydantic import ValidationError

from ai.interfaces import AgentInput
from ai.llm_security import sanitize_error_message
from ai.schemas.outputs import EventContext, EvidenceItem, LogAnalystOutput
from ai.state import InvestigationState, utcnow_iso

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

PROMPT_PATH: Path = Path(__file__).resolve().parents[1] / "prompts" / "log_analyst.md"

DEFAULT_MAX_RETRIES: int = 2
MAX_RETRIES_ENV_VAR: str = "AGENT_MAX_RETRIES"

# Untrusted, attacker-controlled fields (frozen Agent Contracts v1.1, section 7).
# Fields absent from a given contract model are simply skipped at render time.
UNTRUSTED_EVENT_FIELDS: tuple[str, ...] = (
    "raw_payload",
    "username",
    "src_ip",
    "dst_ip",
    "rule_description",
    "full_log",
    "artifact_data",
)

_MAX_RETRY_CONTEXT_CHARS: int = 1500


class LogAnalystAgentError(RuntimeError):
    """Raised when the Log Analyst cannot produce a valid, grounded output."""

    def __init__(self, message: str, *, attempts: int = 0) -> None:
        super().__init__(message)
        self.attempts = attempts


@runtime_checkable
class LLMRunnable(Protocol):
    """Minimal protocol satisfied by any LangChain/other LLM client we accept."""

    def invoke(self, prompt: str) -> Any: ...


def _env_int(name: str, default: int, minimum: int) -> int:
    """Read a non-negative integer env var; fall back on missing/invalid values."""

    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value >= minimum else default


def _extract_json_object(text: Any) -> dict[str, Any]:
    """Parse an LLM reply into a dict, tolerating markdown code fences."""

    cleaned = str(text).strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise ValueError(f"LLM output is not a JSON object: {cleaned[:200]!r}") from None
        data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("LLM output JSON must be a single object")
    return data


def _wrap_untrusted(value: Any) -> str:
    """Serialize one untrusted value inside explicit injection-delimiter tags."""

    serialized = json.dumps(value, ensure_ascii=False, default=str)
    return f"<untrusted_telemetry>\n{serialized}\n</untrusted_telemetry>"


def _serialize_prior_output(value: Any) -> str:
    """Render one prior agent output (model, mapping, or JSON string) safely."""

    if value is None:
        return "null"
    if hasattr(value, "model_dump_json"):
        return str(value.model_dump_json())
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


def _build_user_message(agent_input: AgentInput, retry_context: str | None = None) -> str:
    """Build the user message with untrusted telemetry strictly delimited.

    Trusted platform fields (``event_id``, ``event_category``, ``rule_level``,
    ``occurred_at``, evidence IDs) stay OUTSIDE the delimiters; every
    attacker-controlled field is wrapped individually inside
    ``<untrusted_telemetry>`` so the system prompt's data-only rule applies.
    """

    sections: list[str] = []

    sections.append("<investigation>")
    sections.append(f"incident_id: {agent_input.incident_id}")
    sections.append("</investigation>")

    prior_outputs = agent_input.prior_outputs
    if isinstance(prior_outputs, Mapping):
        correlation = prior_outputs.get("correlation_agent")
    else:  # defensive: tolerate legacy model-shaped prior_outputs
        correlation = getattr(prior_outputs, "correlation_agent", None)

    sections.append("<prior_outputs>")
    sections.append(f"correlation_agent: {_serialize_prior_output(correlation)}")
    sections.append("</prior_outputs>")

    sections.append("<evidence_catalog>")
    if not agent_input.evidence:
        sections.append("(no evidence registered)")
    for item in agent_input.evidence:
        sections.append(
            f"evidence_id: {item.id} | event_id: {item.event_id or 'null'} | "
            f"evidence_type: {item.evidence_type}"
        )
        sections.append(
            _wrap_untrusted(
                {"description": item.description, "artifact_data": item.artifact_data}
            )
        )
    sections.append("</evidence_catalog>")

    sections.append("<events>")
    if not agent_input.events:
        sections.append("(no events)")
    for event in agent_input.events:
        category = event.event_category.value if event.event_category is not None else "null"
        sections.append(
            f'<event event_id="{event.id}" '
            f'event_category="{category}" '
            f'rule_level="{event.rule_level}" '
            f'occurred_at="{event.occurred_at}">'
        )
        for field_name in UNTRUSTED_EVENT_FIELDS:
            value = getattr(event, field_name, None)
            if value is None:
                continue
            sections.append(f'<field name="{field_name}">')
            sections.append(_wrap_untrusted(value))
            sections.append("</field>")
        sections.append("</event>")
    sections.append("</events>")

    if retry_context:
        sections.append("<validation_errors>")
        sections.append(retry_context)
        sections.append("</validation_errors>")

    return "\n".join(sections)


def validate_log_analyst_references(output: LogAnalystOutput, agent_input: AgentInput) -> None:
    """Strict reference integrity guard (golden rule #3).

    Cross-checks every ``event_id`` in ``output.event_classifications`` against
    the valid input event IDs and every ``evidence_id`` against the valid input
    evidence IDs. Raises ``ValueError`` for any fabricated/unknown ID.
    (Empty ``evidence_ids`` is already rejected by the schema itself.)
    """

    valid_event_ids = {event.id for event in agent_input.events}
    valid_evidence_ids = {item.id for item in agent_input.evidence}

    cited_event_ids = {classification.event_id for classification in output.event_classifications}
    unknown_event_ids = sorted(cited_event_ids - valid_event_ids)

    unknown_evidence_ids: set[str] = set()
    for classification in output.event_classifications:
        unknown_evidence_ids.update(set(classification.evidence_ids) - valid_evidence_ids)

    problems: list[str] = []
    if unknown_event_ids:
        problems.append(
            "fabricated/unknown event_id(s) not present in AgentInput: "
            + ", ".join(unknown_event_ids)
        )
    if unknown_evidence_ids:
        problems.append(
            "fabricated/unknown evidence_id(s) not present in AgentInput: "
            + ", ".join(sorted(unknown_evidence_ids))
        )
    if problems:
        raise ValueError("Log Analyst reference validation failed — " + "; ".join(problems))


class LogAnalystAgent:
    """Deterministic wrapper for the Tier-2 SOC Log Analyst agent."""

    def __init__(
        self,
        llm: LLMRunnable | None = None,
        *,
        max_retries: int | None = None,
    ) -> None:
        self.llm = llm
        self.max_retries = (
            _env_int(MAX_RETRIES_ENV_VAR, DEFAULT_MAX_RETRIES, 0)
            if max_retries is None
            else max_retries
        )
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        self.system_prompt = PROMPT_PATH.read_text(encoding="utf-8")

    @property
    def total_attempts(self) -> int:
        """Initial attempt + configured retries."""

        return 1 + self.max_retries

    # -- LLM invocation ---------------------------------------------------

    def _invoke_llm(self, user_message: str) -> str:
        """Call the injected LLM (timeouts are owned by the orchestrator)."""

        if self.llm is None:  # pragma: no cover - guarded earlier in analyze()
            raise LogAnalystAgentError(
                "No LLM client configured for the Log Analyst agent (inject one via `llm`).",
                attempts=1,
            )
        prompt = f"{self.system_prompt}\n\n---\n\n{user_message}"
        result = self.llm.invoke(prompt)
        content = getattr(result, "content", result)
        if isinstance(content, list):  # some chat models return content blocks
            content = "".join(str(part) for part in content)
        return str(content)

    def _safe_error(self, exc: BaseException) -> str:
        """Redact provider keys before an error is retried or persisted in state."""

        return sanitize_error_message(
            f"{type(exc).__name__}: {exc}" if not isinstance(exc, LogAnalystAgentError) else str(exc),
            _MAX_RETRY_CONTEXT_CHARS,
            secrets=(getattr(self.llm, "_api_key", "") or "",),
        )

    # -- Main entry point --------------------------------------------------

    def analyze(self, agent_input: AgentInput) -> LogAnalystOutput:
        """Classify events with retries; returns a validated, reference-checked
        ``LogAnalystOutput`` or raises ``LogAnalystAgentError``.

        Total LLM calls are bounded by ``1 + max_retries`` (3 by default).
        """

        if self.llm is None:
            raise LogAnalystAgentError(
                "No LLM client configured for the Log Analyst agent (inject one via `llm`).",
                attempts=1,
            )

        last_error: str | None = None
        for attempt in range(1, self.total_attempts + 1):
            user_message = _build_user_message(agent_input, retry_context=last_error)
            try:
                raw_output = self._invoke_llm(user_message)
                data = _extract_json_object(raw_output)
                output = LogAnalystOutput.model_validate(data)
                validate_log_analyst_references(output, agent_input)
                return output
            except (LogAnalystAgentError, ValidationError, ValueError) as exc:
                last_error = self._safe_error(exc)
            except Exception as exc:  # transient LLM/transport failures (e.g. fakes in tests)
                last_error = self._safe_error(exc)
                # Back off on HTTP 429 (rate limit) before the next attempt.
                if "429" in str(exc) and attempt < self.total_attempts:
                    time.sleep(5 * attempt)

        raise LogAnalystAgentError(
            f"Log Analyst failed after {self.total_attempts} attempt(s). Last error: {last_error}",
            attempts=self.total_attempts,
        )

    def __call__(self, agent_input: AgentInput) -> LogAnalystOutput:
        """Satisfy ``ai.interfaces.AgentCallable`` so the agent can be registered
        directly in an ``AgentRegistry`` (``registry.register("log_analyst", agent)``)."""

        return self.analyze(agent_input)


# ---------------------------------------------------------------------------
# LangGraph-compatible node
# ---------------------------------------------------------------------------


def _as_list(state: Mapping[str, Any], key: str) -> list[Any]:
    value = state.get(key)
    if value is None:
        return []
    if isinstance(value, list):
        return value
    raise ValueError(f"state[{key!r}] must be a list, got {type(value).__name__}")


def _build_agent_input_from_state(state: Mapping[str, Any]) -> AgentInput:
    """Assemble an ``AgentInput`` from an ``InvestigationState`` (dicts or models)."""

    events: list[EventContext] = [
        item if isinstance(item, EventContext) else EventContext.model_validate(item)
        for item in _as_list(state, "normalized_events")
    ]
    evidence: list[EvidenceItem] = [
        item if isinstance(item, EvidenceItem) else EvidenceItem.model_validate(item)
        for item in _as_list(state, "evidence_references")
    ]
    prior_outputs: dict[str, Any] = {}
    correlated = state.get("correlated_groups")
    if correlated is not None:
        prior_outputs["correlation_agent"] = correlated
    return AgentInput(
        incident_id=str(state.get("incident_id") or ""),
        events=events,
        evidence=evidence,
        prior_outputs=prior_outputs,
    )


def _existing_entries(state: Mapping[str, Any], key: str) -> list[dict[str, Any]]:
    value = state.get(key)
    if isinstance(value, list):
        return [entry for entry in value if isinstance(entry, dict)]
    return []


def run_log_analyst(
    state: InvestigationState, *, llm: LLMRunnable | None = None
) -> dict[str, Any]:
    """LangGraph node: ``state -> partial state update``. NEVER raises.

    On success returns ``{"log_analysis": <LogAnalystOutput as json-safe dict>}``.

    On unrecoverable failure it records the failure twice for compatibility:

    * ``agent_errors`` — the PR #4 node-level contract
      (``{"agent": "log_analyst", "error": str, "attempt": int}``).
    * ``errors`` — the frozen ``develop`` ``InvestigationState`` structured
      error record consumed by :mod:`ai.nodes` / the finalizer.

    In both cases ``log_analysis`` is ``None`` so the orchestrator can persist
    the failure and continue running the remaining agents.
    """

    agent = LogAnalystAgent(llm=llm)
    try:
        agent_input = _build_agent_input_from_state(state)
        output = agent.analyze(agent_input)
    except Exception as exc:  # node must never crash the pipeline
        attempts = getattr(exc, "attempts", None) or agent.total_attempts
        message = sanitize_error_message(
            str(exc),
            _MAX_RETRY_CONTEXT_CHARS,
            secrets=(getattr(llm, "_api_key", "") or "",),
        )
        agent_errors = [
            *_existing_entries(state, "agent_errors"),
            {"agent": "log_analyst", "error": message, "attempt": attempts},
        ]
        structured_errors = [
            *_existing_entries(state, "errors"),
            {
                "stage": "log_analyst",
                "error_type": type(exc).__name__,
                "message": message,
                "attempt": attempts,
                "recoverable": False,
                "timestamp": utcnow_iso(),
            },
        ]
        return {
            "log_analysis": None,
            "agent_errors": agent_errors,
            "errors": structured_errors,
        }
    return {"log_analysis": output.model_dump(mode="json")}


__all__ = [
    "DEFAULT_MAX_RETRIES",
    "LLMRunnable",
    "LogAnalystAgent",
    "LogAnalystAgentError",
    "MAX_RETRIES_ENV_VAR",
    "PROMPT_PATH",
    "UNTRUSTED_EVENT_FIELDS",
    "_build_user_message",
    "run_log_analyst",
    "validate_log_analyst_references",
]
