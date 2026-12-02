"""Log Analyst agent: deterministic wrapper around an LLM classifier.

Execution model (Agent Contracts v1.1, section 2):

* **Prompt-injection sanitization** — every untrusted telemetry field is
  wrapped in explicit ``<untrusted_telemetry>...</untrusted_telemetry>``
  delimiters before the user message is built.
* **Structured output** — the LLM reply is parsed to JSON and validated with
  the strict ``LogAnalystOutput`` schema (``extra="forbid"``, closed enums).
* **Reference integrity guard** — every cited ``event_id`` / ``evidence_id``
  is cross-checked against the ``AgentInput``; fabricated IDs raise.
* **Resilience** — a configurable timeout (default 30s via
  ``AGENT_TIMEOUT_SECONDS``) and up to 2 retries (``AGENT_MAX_RETRIES``) on
  transient LLM / validation / reference failures. The LangGraph node
  ``run_log_analyst`` never crashes the pipeline: unrecoverable failures are
  appended to ``agent_errors`` in the shared ``InvestigationState``.

The LLM client is injected (``llm`` parameter): any object exposing
``invoke(prompt: str) -> Any`` works — the project's configured LangChain
runnable in production, deterministic fake LLMs in CI tests (no API keys, no
network). The package has no hard dependency on LangChain/LangGraph.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from pydantic import ValidationError

from ai.schemas.inputs import AgentInput, EventContext, EvidenceItem, PriorOutputs
from ai.schemas.outputs import CorrelationOutput, LogAnalystOutput

if TYPE_CHECKING:  # ai/state.py is owned by the Orchestrator lead (Mina)
    from ai.state import InvestigationState
else:  # Runtime fallback until ai/state.py lands — structural duck-typing.
    InvestigationState = dict  # type: ignore[assignment,misc]

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

PROMPT_PATH: Path = Path(__file__).resolve().parents[1] / "prompts" / "log_analyst.md"

DEFAULT_TIMEOUT_SECONDS: float = 30.0
DEFAULT_MAX_RETRIES: int = 2
TIMEOUT_ENV_VAR: str = "AGENT_TIMEOUT_SECONDS"
MAX_RETRIES_ENV_VAR: str = "AGENT_MAX_RETRIES"

# Untrusted, attacker-controlled event fields (Agent Contracts v1.1, section 7).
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
    """Read a positive/zero integer env var; fall back on missing/invalid values."""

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


def _build_user_message(agent_input: AgentInput, retry_context: str | None = None) -> str:
    """Build the user message with untrusted telemetry strictly delimited.

    Trusted platform fields (``event_id``, ``event_category``, ``rule_level``,
    ``occurred_at``, evidence IDs) stay OUTSIDE the delimiters; every
    attacker-controlled field is wrapped individually inside
    ``<untrusted_telemetry>`` so the system prompt's data-only rule applies.
    """

    sections: list[str] = []

    sections.append("<investigation>")
    sections.append(f"investigation_id: {agent_input.investigation_id}")
    sections.append(f"incident_id: {agent_input.incident_id}")
    sections.append("</investigation>")

    sections.append("<prior_outputs>")
    correlation = agent_input.prior_outputs.correlation_agent
    sections.append(
        f"correlation_agent: {correlation.model_dump_json() if correlation is not None else 'null'}"
    )
    sections.append("</prior_outputs>")

    sections.append("<evidence_catalog>")
    if not agent_input.evidence:
        sections.append("(no evidence registered)")
    for item in agent_input.evidence:
        sections.append(
            f"evidence_id: {item.evidence_id} | event_id: {item.event_id or 'null'} | "
            f"evidence_type: {item.evidence_type} | integrity_hash: {item.integrity_hash or 'null'}"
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
        sections.append(
            f'<event event_id="{event.event_id}" '
            f'event_category="{event.event_category.value}" '
            f'rule_level="{event.rule_level}" '
            f'occurred_at="{event.occurred_at.isoformat()}">'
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

    valid_event_ids = {event.event_id for event in agent_input.events}
    valid_evidence_ids = {item.evidence_id for item in agent_input.evidence}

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
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        self.llm = llm
        self.timeout_seconds = (
            _env_int(TIMEOUT_ENV_VAR, DEFAULT_TIMEOUT_SECONDS, 1)
            if timeout_seconds is None
            else timeout_seconds
        )
        self.max_retries = (
            _env_int(MAX_RETRIES_ENV_VAR, DEFAULT_MAX_RETRIES, 0)
            if max_retries is None
            else max_retries
        )
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0")
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        self.system_prompt = PROMPT_PATH.read_text(encoding="utf-8")

    @property
    def total_attempts(self) -> int:
        """Initial attempt + configured retries."""

        return 1 + self.max_retries

    # -- LLM invocation ---------------------------------------------------

    def _invoke_llm(self, user_message: str) -> str:
        """Call the injected LLM with the 30s (configurable) timeout guard."""

        if self.llm is None:  # pragma: no cover - guarded earlier in analyze()
            raise LogAnalystAgentError(
                "No LLM client configured for the Log Analyst agent (inject one via `llm`).",
                attempts=1,
            )
        prompt = f"{self.system_prompt}\n\n---\n\n{user_message}"
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self._call_llm, prompt)
            try:
                result = future.result(timeout=self.timeout_seconds)
            except FuturesTimeoutError as exc:
                future.cancel()
                raise LogAnalystAgentError(
                    f"LLM call exceeded the {self.timeout_seconds}s timeout."
                ) from exc
        content = getattr(result, "content", result)
        if isinstance(content, list):  # some chat models return content blocks
            content = "".join(str(part) for part in content)
        return str(content)

    def _call_llm(self, prompt: str) -> Any:
        assert self.llm is not None  # narrows the type inside the worker thread
        return self.llm.invoke(prompt)

    # -- Main entry point --------------------------------------------------

    def analyze(self, agent_input: AgentInput) -> LogAnalystOutput:
        """Classify events with timeout + retries; returns a validated,
        reference-checked ``LogAnalystOutput`` or raises ``LogAnalystAgentError``.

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
                last_error = str(exc)[:_MAX_RETRY_CONTEXT_CHARS]
            except Exception as exc:  # transient LLM/transport failures (e.g. fakes in tests)
                last_error = f"{type(exc).__name__}: {exc}"[:_MAX_RETRY_CONTEXT_CHARS]

        raise LogAnalystAgentError(
            f"Log Analyst failed after {self.total_attempts} attempt(s). Last error: {last_error}",
            attempts=self.total_attempts,
        )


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
        for item in _as_list(state, "events")
    ]
    evidence: list[EvidenceItem] = [
        item if isinstance(item, EvidenceItem) else EvidenceItem.model_validate(item)
        for item in _as_list(state, "evidence_catalog")
    ]
    correlation_raw = state.get("deterministic_correlation")
    correlation: CorrelationOutput | None = None
    if correlation_raw is not None:
        correlation = (
            correlation_raw
            if isinstance(correlation_raw, CorrelationOutput)
            else CorrelationOutput.model_validate(correlation_raw)
        )
    return AgentInput(
        investigation_id=str(state.get("investigation_id") or ""),
        incident_id=str(state.get("incident_id") or ""),
        events=events,
        evidence=evidence,
        prior_outputs=PriorOutputs(correlation_agent=correlation),
    )


def run_log_analyst(
    state: InvestigationState, *, llm: LLMRunnable | None = None
) -> dict[str, Any]:
    """LangGraph node: ``state -> partial state update``. NEVER raises.

    On success returns ``{"log_analysis": <LogAnalystOutput as json-safe dict>}``.
    On unrecoverable failure returns ``{"log_analysis": None, "agent_errors":
    [..., {"agent": "log_analyst", "error": str, "attempt": int}]}`` so the
    orchestrator can persist the failure and continue with the other agents.
    """

    agent = LogAnalystAgent(llm=llm)
    try:
        agent_input = _build_agent_input_from_state(state)
        output = agent.analyze(agent_input)
    except Exception as exc:  # node must never crash the pipeline
        attempts = getattr(exc, "attempts", None) or agent.total_attempts
        error_entry = {"agent": "log_analyst", "error": str(exc), "attempt": attempts}
        existing_errors: list[dict[str, Any]] = []
        try:
            existing_errors = list(_as_list(state, "agent_errors"))
        except Exception:  # pragma: no cover - malformed agent_errors are replaced
            existing_errors = []
        return {
            "log_analysis": None,
            "agent_errors": [*existing_errors, error_entry],
        }
    return {"log_analysis": output.model_dump(mode="json")}


__all__ = [
    "DEFAULT_MAX_RETRIES",
    "DEFAULT_TIMEOUT_SECONDS",
    "LLMRunnable",
    "LogAnalystAgent",
    "LogAnalystAgentError",
    "MAX_RETRIES_ENV_VAR",
    "PROMPT_PATH",
    "TIMEOUT_ENV_VAR",
    "UNTRUSTED_EVENT_FIELDS",
    "_build_user_message",
    "run_log_analyst",
    "validate_log_analyst_references",
]
