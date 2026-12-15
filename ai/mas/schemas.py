"""Strict Pydantic schemas for the Anthropic four-agent SOC pipeline."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

AGENT_ROLES: tuple[str, ...] = (
    "telemetry_forensics",
    "threat_intel_mitre",
    "offensive_pentest",
    "lead_soc_commander",
)

AGENT_TITLES: dict[str, str] = {
    "telemetry_forensics": "Telemetry / Forensics Analyst",
    "threat_intel_mitre": "Threat Intel / MITRE ATT&CK Analyst",
    "offensive_pentest": "Offensive / Pentest Analyst",
    "lead_soc_commander": "Lead SOC Commander",
}

AGENT_DESCRIPTIONS: dict[str, str] = {
    "telemetry_forensics": "Reconstructs facts and timeline from telemetry with event-ID citations.",
    "threat_intel_mitre": "Maps observed behavior to MITRE ATT&CK techniques with evidence.",
    "offensive_pentest": "Models adversary attack paths and safe validation tests.",
    "lead_soc_commander": "Synthesizes findings, verdict, severity, and prioritized actions.",
}


class MasSchemaError(Exception):
    """Raised when an agent returns JSON failing its strict Pydantic contract."""

    def __init__(self, role: str, message: str) -> None:
        self.role = role
        self.message = message
        super().__init__(f"{role} output invalid: {message}")


class CitationValidationError(MasSchemaError):
    """Raised when an agent cites unknown input event IDs."""


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TimelineItem(_StrictModel):
    time: str = Field(min_length=1, max_length=128)
    event_ids: list[str] = Field(min_length=1, max_length=20)
    description: str = Field(min_length=1, max_length=1000)


class TelemetryForensicsOutput(_StrictModel):
    agent: Literal["telemetry_forensics"] = "telemetry_forensics"
    summary: str = Field(min_length=1, max_length=4000)
    key_findings: list[str] = Field(min_length=1, max_length=20)
    timeline: list[TimelineItem] = Field(default_factory=list, max_length=50)
    indicators: list[str] = Field(default_factory=list, max_length=30)
    cited_event_ids: list[str] = Field(default_factory=list, max_length=50)


class MitreTechnique(_StrictModel):
    technique_id: str = Field(pattern=r"^T\d{4}(?:\.\d{3})?$", max_length=16)
    technique_name: str = Field(min_length=1, max_length=200)
    tactic: str = Field(min_length=1, max_length=128)
    evidence_event_ids: list[str] = Field(min_length=1, max_length=20)
    rationale: str = Field(min_length=1, max_length=1000)


class ThreatIntelMitreOutput(_StrictModel):
    agent: Literal["threat_intel_mitre"] = "threat_intel_mitre"
    summary: str = Field(min_length=1, max_length=4000)
    techniques: list[MitreTechnique] = Field(default_factory=list, max_length=20)
    cited_event_ids: list[str] = Field(default_factory=list, max_length=50)


class ValidationTest(_StrictModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=1000)
    event_ids: list[str] = Field(default_factory=list, max_length=20)


class OffensivePentestOutput(_StrictModel):
    agent: Literal["offensive_pentest"] = "offensive_pentest"
    summary: str = Field(min_length=1, max_length=4000)
    attack_paths: list[str] = Field(default_factory=list, max_length=20)
    validation_tests: list[ValidationTest] = Field(default_factory=list, max_length=20)
    risk_rating: Literal["low", "medium", "high", "critical"]
    cited_event_ids: list[str] = Field(default_factory=list, max_length=50)


class RecommendedAction(_StrictModel):
    action_type: str = Field(min_length=1, max_length=100)
    priority: Literal["low", "medium", "high", "immediate"]
    description: str = Field(min_length=1, max_length=1000)
    requires_approval: bool = True
    event_ids: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("requires_approval")
    @classmethod
    def always_requires_approval(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("recommended actions must require human approval")
        return True


class LeadSocCommanderOutput(_StrictModel):
    agent: Literal["lead_soc_commander"] = "lead_soc_commander"
    summary: str = Field(min_length=1, max_length=5000)
    verdict: Literal["likely_compromise", "suspicious", "benign", "inconclusive"]
    severity: Literal["low", "medium", "high", "critical"]
    prioritized_actions: list[RecommendedAction] = Field(
        default_factory=list, max_length=15
    )
    cited_event_ids: list[str] = Field(default_factory=list, max_length=50)
    confidence: float = Field(ge=0.0, le=1.0)


ROLE_MODELS: dict[str, type[_StrictModel]] = {
    "telemetry_forensics": TelemetryForensicsOutput,
    "threat_intel_mitre": ThreatIntelMitreOutput,
    "offensive_pentest": OffensivePentestOutput,
    "lead_soc_commander": LeadSocCommanderOutput,
}


VERDICT_SYNONYMS = {
    "likely_compromise": "likely_compromise",
    "likely compromise": "likely_compromise",
    "likely_compromised": "likely_compromise",
    "compromise": "likely_compromise",
    "compromised": "likely_compromise",
    "suspicious": "suspicious",
    "suspect": "suspicious",
    "benign": "benign",
    "clean": "benign",
    "false_positive": "benign",
    "false positive": "benign",
    "inconclusive": "inconclusive",
    "unknown": "inconclusive",
    "undetermined": "inconclusive",
}
SEVERITY_SYNONYMS = {
    "low": "low",
    "info": "low",
    "informational": "low",
    "negligible": "low",
    "medium": "medium",
    "moderate": "medium",
    "med": "medium",
    "high": "high",
    "elevated": "high",
    "severe": "high",
    "critical": "critical",
    "crit": "critical",
}
PRIORITY_SYNONYMS = {
    "low": "low",
    "medium": "medium",
    "moderate": "medium",
    "normal": "medium",
    "high": "high",
    "urgent": "immediate",
    "critical": "immediate",
    "immediate": "immediate",
}


def _enum_value(value: object, synonyms: dict[str, str]) -> object:
    """Normalize an enum-like model value (case/spaces/synonyms) when possible."""
    if not isinstance(value, str):
        return value
    key = value.strip().casefold().replace("-", "_").replace(" ", "_")
    return synonyms.get(key, value.strip().casefold().replace(" ", "_"))


def _normalize_output(role: str, data: dict) -> dict:
    if not isinstance(data, dict):
        return data
    out = dict(data)
    if role == "lead_soc_commander":
        if "verdict" in out:
            out["verdict"] = _enum_value(out["verdict"], VERDICT_SYNONYMS)
        if "severity" in out:
            out["severity"] = _enum_value(out["severity"], SEVERITY_SYNONYMS)
        actions = out.get("prioritized_actions")
        if isinstance(actions, list):
            fixed = []
            for item in actions:
                if isinstance(item, dict):
                    item = dict(item)
                    if "priority" in item:
                        item["priority"] = _enum_value(item["priority"], PRIORITY_SYNONYMS)
                fixed.append(item)
            out["prioritized_actions"] = fixed
    elif role == "offensive_pentest" and "risk_rating" in out:
        out["risk_rating"] = _enum_value(out["risk_rating"], SEVERITY_SYNONYMS)
    elif role == "threat_intel_mitre":
        techniques = out.get("techniques")
        if isinstance(techniques, list):
            fixed = []
            for item in techniques:
                if isinstance(item, dict):
                    item = dict(item)
                    tid = item.get("technique_id")
                    if isinstance(tid, str):
                        item["technique_id"] = tid.strip().upper()
                fixed.append(item)
            out["techniques"] = fixed
    return out


def parse_agent_output(role: str, data: dict) -> _StrictModel:
    model = ROLE_MODELS[role]
    normalized = _normalize_output(role, data)
    try:
        return model.model_validate(normalized)
    except ValidationError as exc:
        first = exc.errors()[0] if exc.errors() else {}
        location = ".".join(str(part) for part in first.get("loc", ()))
        message = str(first.get("msg", "validation failed"))
        raise MasSchemaError(role, f"{location}: {message}" if location else message) from None


def _nested_citations(role: str, output: _StrictModel) -> list[tuple[str, str]]:
    citations: list[tuple[str, str]] = [
        ("cited_event_ids", value) for value in getattr(output, "cited_event_ids", [])
    ]
    if isinstance(output, TelemetryForensicsOutput):
        for item in output.timeline:
            citations.extend(("timeline.event_ids", value) for value in item.event_ids)
    elif isinstance(output, ThreatIntelMitreOutput):
        for item in output.techniques:
            citations.extend(
                ("techniques.evidence_event_ids", value)
                for value in item.evidence_event_ids
            )
    elif isinstance(output, OffensivePentestOutput):
        for item in output.validation_tests:
            citations.extend(("validation_tests.event_ids", value) for value in item.event_ids)
    elif isinstance(output, LeadSocCommanderOutput):
        for item in output.prioritized_actions:
            citations.extend(("prioritized_actions.event_ids", value) for value in item.event_ids)
    return citations


def validate_citations(
    role: str, output: _StrictModel, valid_event_ids: set[str]
) -> None:
    """Ensure every cited event ID exists in the input telemetry.

    If telemetry contains no event IDs (e.g. free-text only), citations must be
    empty. When telemetry IDs exist, each agent must cite at least one and may
    only cite IDs present in the input.
    """
    citations = _nested_citations(role, output)
    unknown = sorted({value for _field, value in citations if value not in valid_event_ids})
    if unknown:
        raise CitationValidationError(
            role, f"unknown event IDs cited: {', '.join(unknown[:5])}"
        )
    top_level = list(getattr(output, "cited_event_ids", []))
    invalid_top = sorted({value for value in top_level if value not in valid_event_ids})
    if invalid_top:
        raise CitationValidationError(
            role, f"unknown cited_event_ids: {', '.join(invalid_top[:5])}"
        )
    if valid_event_ids and not top_level:
        raise CitationValidationError(role, "must cite at least one input event_id")
