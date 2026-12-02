"""
SentinelX AI - Agent Contracts v1.1  (SINGLE SOURCE OF TRUTH for agent I/O)

v1.1: aligned with the implemented backend (apps/api/app/schemas/*.py):
      event_category / src_ip / dst_ip / occurred_at / rule_level / artifact_data /
      operational_risk / priority 'immediate'.

Rules:
  * Every agent output MUST validate against its model below. Failure = validation failure.
  * extra="forbid": unknown fields are rejected (no silent renaming).
  * Any change to this file needs a PR approved by Mina (AI) + Abdullah (Backend).
  * IDs are plain strings here; real existence is checked by validate_references().
  * confidence is 0.0-1.0 (maps to incidents.confidence_score / attack_techniques.confidence).
"""
from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------- enums
class EventCategory(str, Enum):
    """Identical to apps/api/app/schemas/events.py::EventCategory. Do not add values here alone."""
    authentication_failure = "authentication_failure"
    authentication_success = "authentication_success"
    privilege_escalation = "privilege_escalation"
    process_execution = "process_execution"
    network_connection = "network_connection"
    file_modification = "file_modification"
    malware_detection = "malware_detection"
    policy_violation = "policy_violation"
    other = "other"


class Severity(str, Enum):  # matches contracts/incident.schema.json
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class Priority(str, Enum):  # matches contracts/response.schema.json
    low = "low"
    medium = "medium"
    high = "high"
    immediate = "immediate"


class OperationalRisk(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class Relationship(str, Enum):
    same_source_ip = "same_source_ip"
    same_username = "same_username"
    same_agent = "same_agent"
    same_source_and_username = "same_source_and_username"
    ordered_sequence = "ordered_sequence"


class Certainty(str, Enum):
    """Never 'confirmed' from the LLM alone. Backend may upgrade only with deterministic proof."""
    unknown = "unknown"
    possible = "possible"
    probable = "probable"


class ActionType(str, Enum):
    investigate_account = "investigate_account"
    review_login_history = "review_login_history"
    create_ticket = "create_ticket"
    notify_soc = "notify_soc"
    recommend_password_reset = "recommend_password_reset"
    recommend_block_ip = "recommend_block_ip"          # recommendation only, never auto-executed
    recommend_isolate_host = "recommend_isolate_host"  # recommendation only, never auto-executed


# ---------------------------------------------------------------- shared types
Id = Annotated[str, Field(min_length=1, max_length=64)]
Confidence = Annotated[float, Field(ge=0.0, le=1.0)]
Text = Annotated[str, Field(min_length=1, max_length=1000)]
MitreId = Annotated[str, Field(pattern=r"^T\d{4}(\.\d{3})?$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------- INPUTS (built by Backend, never by the LLM)
class EvidenceItem(Strict):
    id: Id
    event_id: Id | None = None
    evidence_type: str
    description: str
    artifact_data: dict[str, Any] = Field(default_factory=dict)


class EventContext(Strict):
    """Built from security_events. Field names = backend names."""
    id: Id
    occurred_at: str                                   # ISO-8601 UTC
    event_category: EventCategory | None = None
    rule_id: str
    rule_level: int = Field(ge=0, le=16)               # TODO: tighten to 15 when backend does (Wazuh max = 15)
    rule_description: str
    agent_id: str | None = None
    agent_name: str | None = None
    src_ip: str | None = None
    dst_ip: str | None = None
    username: str | None = None


class AgentInput(Strict):
    incident_id: Id
    events: list[EventContext]
    evidence: list[EvidenceItem]                       # agents may ONLY cite ids found here
    prior_outputs: dict[str, Any] = Field(default_factory=dict)  # earlier agent outputs, keyed by agent name


# ---------------------------------------------------------------- A. Log Analyst
class EventClassification(Strict):
    event_id: Id
    classification: EventCategory
    reason: Text
    evidence_ids: Annotated[list[Id], Field(min_length=1)]
    confidence: Confidence


class LogAnalystOutput(Strict):
    agent: Literal["log_analyst"]
    event_classifications: list[EventClassification]
    summary: Text
    uncertainties: list[str]


# ---------------------------------------------------------------- B. Correlation (Python rules, not LLM)
class Correlation(Strict):
    event_ids: Annotated[list[Id], Field(min_length=2)]
    relationship: Relationship
    time_window_minutes: Annotated[int, Field(ge=1, le=1440)]
    reason: Text
    confidence: Confidence


class CorrelationOutput(Strict):
    agent: Literal["correlation_agent"]
    correlations: list[Correlation]
    candidate_incident: bool


# ---------------------------------------------------------------- C. Threat Hunter
class Technique(Strict):
    technique_id: MitreId
    technique_name: Text
    tactic: Text
    evidence_ids: Annotated[list[Id], Field(min_length=1)]
    confidence: Confidence
    rationale: Text                                    # required by attack_techniques.rationale


class Hypothesis(Strict):
    name: Text
    techniques: Annotated[list[Technique], Field(min_length=1)]
    supporting_evidence: Annotated[list[Id], Field(min_length=1)]
    missing_evidence: list[str]


class ThreatHunterOutput(Strict):
    agent: Literal["threat_hunter"]
    hypotheses: list[Hypothesis]


# ---------------------------------------------------------------- D. Incident Analyst
class IncidentAnalystOutput(Strict):
    agent: Literal["incident_analyst"]
    title: Annotated[str, Field(min_length=1, max_length=255)]
    severity: Severity                                 # advisory; final severity comes from risk_engine score
    confidence: Confidence
    risk_factors: Annotated[list[str], Field(min_length=1)]
    evidence_ids: Annotated[list[Id], Field(min_length=1)]
    timeline_event_ids: Annotated[list[Id], Field(min_length=1)]
    conclusion: Text                                   # -> investigations.executive_summary
    conclusion_certainty: Certainty
    evidence_sufficient: bool                          # -> investigations.evidence_sufficient
    limitations: list[str]                             # -> investigations.limitations


# ---------------------------------------------------------------- E. Response Advisor
class RecommendedAction(Strict):
    action_type: ActionType
    description: Text
    priority: Priority
    requires_approval: Literal[True]                   # always True in MVP; False = validation failure
    operational_risk: OperationalRisk                  # -> response_actions.operational_risk
    reason: Text


class ResponseAdvisorOutput(Strict):
    agent: Literal["response_advisor"]
    recommended_actions: list[RecommendedAction]
    do_not_execute: list[str]


# ---------------------------------------------------------------- referential check (anti-hallucination)
class UnknownReferenceError(ValueError):
    pass


_EVIDENCE_KEYS = {"evidence_ids", "supporting_evidence"}
_EVENT_KEYS = {"event_id", "event_ids", "timeline_event_ids"}


def _walk(obj: Any, evidence: set[str], events: set[str]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            target = evidence if key in _EVIDENCE_KEYS else events if key in _EVENT_KEYS else None
            if target is not None:
                target.update([value] if isinstance(value, str) else [v for v in value if isinstance(v, str)])
            _walk(value, evidence, events)
    elif isinstance(obj, list):
        for item in obj:
            _walk(item, evidence, events)


def validate_references(output: BaseModel, known_event_ids: set[str], known_evidence_ids: set[str]) -> None:
    """Reject any output citing an event/evidence id that the Backend did not give the agent."""
    used_evidence: set[str] = set()
    used_events: set[str] = set()
    _walk(output.model_dump(mode="json"), used_evidence, used_events)
    bad_evidence = used_evidence - known_evidence_ids
    bad_events = used_events - known_event_ids
    if bad_evidence or bad_events:
        raise UnknownReferenceError(f"unknown evidence={sorted(bad_evidence)} events={sorted(bad_events)}")


AGENT_OUTPUT_MODELS: dict[str, type[Strict]] = {
    "log_analyst": LogAnalystOutput,
    "correlation_agent": CorrelationOutput,
    "threat_hunter": ThreatHunterOutput,
    "incident_analyst": IncidentAnalystOutput,
    "response_advisor": ResponseAdvisorOutput,
}
