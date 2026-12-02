"""Pydantic v2 output contracts for the SentinelX-AI multi-agent system.

This module is the **single binding source of truth** for every AI agent
output (Agent Contracts v1.1). Every model enforces the golden rules:

* ``ConfigDict(extra="forbid")`` — any unexpected field raises ``ValidationError``.
* Closed string enums — free-form LLM text is never accepted for classified values.
* ``confidence`` is a float strictly inside ``[0.0, 1.0]`` (never a percentage).
* ``evidence_ids`` is non-empty, unique, and free of blank values.
* ``requires_approval`` is typed ``Literal[True]`` — ``false`` is a validation failure.
* MITRE technique IDs must match ``^T\\d{4}(\\.\\d{3})?$``.
"""

from __future__ import annotations

import re
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# ---------------------------------------------------------------------------
# Closed enums (Agent Contracts v1.1, section 3)
# ---------------------------------------------------------------------------


class EventCategory(str, Enum):
    """Mirrors the Backend ``event_category`` enum identically.

    See ``apps/api/app/schemas/events.py`` — the Backend enum is the source of
    truth and this list must never drift from it.
    """

    AUTHENTICATION_FAILURE = "authentication_failure"
    AUTHENTICATION_SUCCESS = "authentication_success"
    PRIVILEGE_ESCALATION = "privilege_escalation"
    PROCESS_EXECUTION = "process_execution"
    NETWORK_CONNECTION = "network_connection"
    FILE_MODIFICATION = "file_modification"
    MALWARE_DETECTION = "malware_detection"
    POLICY_VIOLATION = "policy_violation"
    OTHER = "other"


class Severity(str, Enum):
    """Closed severity scale used by Incident Analyst output and the Backend."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Priority(str, Enum):
    """Closed priority scale used by Response Advisor output."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    IMMEDIATE = "immediate"


class OperationalRisk(str, Enum):
    """Closed operational risk scale for recommended actions."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Relationship(str, Enum):
    """Closed correlation relationship kinds between events in a group."""

    SAME_SOURCE_IP = "same_source_ip"
    SAME_USERNAME = "same_username"
    SAME_AGENT = "same_agent"
    SAME_SOURCE_AND_USERNAME = "same_source_and_username"
    ORDERED_SEQUENCE = "ordered_sequence"


class Certainty(str, Enum):
    """Closed certainty scale for the Incident Analyst conclusion.

    The LLM must NEVER output ``confirmed`` — only these three values exist.
    """

    UNKNOWN = "unknown"
    POSSIBLE = "possible"
    PROBABLE = "probable"


class ActionType(str, Enum):
    """Closed action types for Response Advisor recommendations."""

    INVESTIGATE_ACCOUNT = "investigate_account"
    REVIEW_LOGIN_HISTORY = "review_login_history"
    CREATE_TICKET = "create_ticket"
    NOTIFY_SOC = "notify_soc"
    RECOMMEND_PASSWORD_RESET = "recommend_password_reset"
    RECOMMEND_BLOCK_IP = "recommend_block_ip"
    RECOMMEND_ISOLATE_HOST = "recommend_isolate_host"


# ---------------------------------------------------------------------------
# MITRE ATT&CK technique ID contract
# ---------------------------------------------------------------------------

MITRE_TECHNIQUE_ID_PATTERN: re.Pattern[str] = re.compile(r"^T\d{4}(\.\d{3})?$")


def is_valid_mitre_technique_id(value: str) -> bool:
    """Return ``True`` when ``value`` matches the closed MITRE technique ID regex.

    Valid examples: ``T1110``, ``T1110.001``. Anything else (``TA0001``,
    ``t1110``, ``T111``) is invalid.
    """

    return bool(MITRE_TECHNIQUE_ID_PATTERN.fullmatch(value))


# ---------------------------------------------------------------------------
# Shared validation helpers
# ---------------------------------------------------------------------------


def _validate_evidence_ids(value: list[str]) -> list[str]:
    """Enforce non-empty, unique, non-blank evidence IDs (golden rule #3)."""

    if not value:
        raise ValueError("evidence_ids must not be empty")
    if any(not item or not item.strip() for item in value):
        raise ValueError("evidence_ids must not contain blank values")
    if len(set(value)) != len(value):
        raise ValueError("evidence_ids must not contain duplicates")
    return value


def _validate_confidence_before(value: Any) -> Any:
    """Reject booleans masquerading as confidence floats (JSON ``true``)."""

    if isinstance(value, bool):
        raise ValueError("confidence must be a float between 0.0 and 1.0, not a boolean")
    return value


def _validate_requires_approval_before(value: Any) -> Any:
    """Human-in-the-loop safety: only ``true`` (literally) is acceptable."""

    if value is False:
        raise ValueError(
            "requires_approval must be True — human-in-the-loop approval is mandatory "
            "for every recommended action (false = validation failure)"
        )
    if value is not True:
        raise ValueError("requires_approval must be the boolean true")
    return True


def _event_ids_validator(value: list[str]) -> list[str]:
    """Enforce non-empty, unique, non-blank event IDs in correlation groups."""

    if not value:
        raise ValueError("event_ids must not be empty")
    if any(not item or not item.strip() for item in value):
        raise ValueError("event_ids must not contain blank values")
    if len(set(value)) != len(value):
        raise ValueError("event_ids must not contain duplicates")
    return value


class _StrictAgentModel(BaseModel):
    """Base for every agent output model: unexpected fields are rejected."""

    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Log Analyst (Anton Hanna)
# ---------------------------------------------------------------------------


class EventClassification(_StrictAgentModel):
    """One event classified by the Log Analyst.

    ``event_id`` and every ``evidence_id`` must already exist in the
    ``AgentInput`` — the reference integrity guard cross-checks them.
    """

    event_id: str = Field(..., min_length=1)
    classification: EventCategory
    reason: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(..., min_length=1)
    confidence: float = Field(..., ge=0.0, le=1.0)

    _evidence_ids_non_empty_unique = field_validator("evidence_ids")(_validate_evidence_ids)
    _confidence_not_bool = field_validator("confidence", mode="before")(_validate_confidence_before)


class LogAnalystOutput(_StrictAgentModel):
    """Structured output of the Log Analyst agent (Agent Contracts v1.1)."""

    agent: Literal["log_analyst"] = "log_analyst"
    event_classifications: list[EventClassification] = Field(..., min_length=1)
    summary: str = Field(..., min_length=1)
    uncertainties: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Correlation Agent (deterministic Python engine + explanation)
# ---------------------------------------------------------------------------


class CorrelationGroup(_StrictAgentModel):
    """A group of events correlated by one closed relationship."""

    group_id: str = Field(..., min_length=1)
    relationship: Relationship
    event_ids: list[str] = Field(..., min_length=1)
    summary: str = Field(..., min_length=1)

    _event_ids_non_empty_unique = field_validator("event_ids")(_event_ids_validator)


class CorrelationOutput(_StrictAgentModel):
    """Output of the Correlation Agent / deterministic correlation engine."""

    agent: Literal["correlation_agent"] = "correlation_agent"
    event_groups: list[CorrelationGroup] = Field(..., min_length=1)
    candidate_incident_thesis: str = Field(..., min_length=1)
    confidence: float = Field(..., ge=0.0, le=1.0)

    _confidence_not_bool = field_validator("confidence", mode="before")(_validate_confidence_before)


# ---------------------------------------------------------------------------
# Threat Hunter (Armia Ayman)
# ---------------------------------------------------------------------------


class Technique(_StrictAgentModel):
    """One MITRE ATT&CK technique mapping backed by at least one evidence ID.

    Maps 1:1 to the ``attack_techniques`` table
    (``tactic``, ``technique_id``, ``technique_name``, ``confidence``,
    ``evidence_ids``, ``rationale``).
    """

    technique_id: str = Field(..., min_length=1)
    technique_name: str = Field(..., min_length=1)
    tactic: str = Field(..., min_length=1)
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence_ids: list[str] = Field(..., min_length=1)
    rationale: str = Field(..., min_length=1)

    _evidence_ids_non_empty_unique = field_validator("evidence_ids")(_validate_evidence_ids)
    _confidence_not_bool = field_validator("confidence", mode="before")(_validate_confidence_before)

    @field_validator("technique_id")
    @classmethod
    def _technique_id_matches_mitre(cls, value: str) -> str:
        if not MITRE_TECHNIQUE_ID_PATTERN.fullmatch(value):
            raise ValueError(
                f"technique_id {value!r} does not match the MITRE technique ID pattern "
                r"^T\d{4}(\.\d{3})?$ (valid examples: T1110, T1110.001)"
            )
        return value


class ThreatHunterOutput(_StrictAgentModel):
    """Structured output of the Threat Hunter agent."""

    agent: Literal["threat_hunter"] = "threat_hunter"
    techniques: list[Technique] = Field(..., min_length=1)
    missing_evidence: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Incident Analyst (Mina Amgad)
# ---------------------------------------------------------------------------


class IncidentAnalystOutput(_StrictAgentModel):
    """Structured output of the Incident Analyst agent.

    ``conclusion_certainty`` is a closed ``Certainty`` — the LLM can never
    output ``confirmed``. ``advisory_severity`` is advisory only: the final
    ``risk_score``/``severity`` are computed by the deterministic Python risk
    engine, never by the LLM.
    """

    agent: Literal["incident_analyst"] = "incident_analyst"
    title: str = Field(..., min_length=1)
    conclusion: str = Field(..., min_length=1)
    conclusion_certainty: Certainty
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence_sufficient: bool
    limitations: list[str] = Field(default_factory=list)
    advisory_severity: Severity

    _confidence_not_bool = field_validator("confidence", mode="before")(_validate_confidence_before)


# ---------------------------------------------------------------------------
# Response Advisor (Armia Ayman)
# ---------------------------------------------------------------------------


class RecommendedAction(_StrictAgentModel):
    """One human-approved response recommendation.

    Maps 1:1 to the ``response_actions`` table (``action_type``, ``priority``,
    ``description``, ``operational_risk``). ``requires_approval`` is typed
    ``Literal[True]``: supplying ``false`` fails validation immediately, so no
    agent output can ever request automatic execution.
    """

    action_type: ActionType
    priority: Priority
    description: str = Field(..., min_length=1)
    operational_risk: OperationalRisk
    requires_approval: Literal[True] = True

    _requires_approval_strict = field_validator("requires_approval", mode="before")(
        _validate_requires_approval_before
    )


class ResponseAdvisorOutput(_StrictAgentModel):
    """Structured output of the Response Advisor agent."""

    agent: Literal["response_advisor"] = "response_advisor"
    recommended_actions: list[RecommendedAction] = Field(..., min_length=1)
    do_not_execute: list[str] = Field(..., min_length=1)


__all__ = [
    "ActionType",
    "Certainty",
    "CorrelationGroup",
    "CorrelationOutput",
    "EventCategory",
    "EventClassification",
    "IncidentAnalystOutput",
    "LogAnalystOutput",
    "MITRE_TECHNIQUE_ID_PATTERN",
    "OperationalRisk",
    "Priority",
    "RecommendedAction",
    "Relationship",
    "ResponseAdvisorOutput",
    "Severity",
    "Technique",
    "ThreatHunterOutput",
    "is_valid_mitre_technique_id",
]
