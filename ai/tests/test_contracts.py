import pytest
from pydantic import ValidationError

from ai.schemas.outputs import (
    AGENT_OUTPUT_MODELS,
    AgentInput,
    CorrelationOutput,
    IncidentAnalystOutput,
    LogAnalystOutput,
    ResponseAdvisorOutput,
    ThreatHunterOutput,
    UnknownReferenceError,
    validate_references,
)

EVENTS = {"e1", "e2"}
EVIDENCE = {"ev1"}


def log_analyst(**over):
    d = {
        "agent": "log_analyst",
        "event_classifications": [
            {
                "event_id": "e1",
                "classification": "authentication_failure",
                "reason": "Repeated SSH authentication failures",
                "evidence_ids": ["ev1"],
                "confidence": 0.94,
            }
        ],
        "summary": "Repeated authentication failures observed",
        "uncertainties": [],
    }
    d.update(over)
    return d


def hunter():
    return {
        "agent": "threat_hunter",
        "hypotheses": [
            {
                "name": "Possible SSH brute force",
                "techniques": [
                    {
                        "technique_id": "T1110",
                        "technique_name": "Brute Force",
                        "tactic": "Credential Access",
                        "evidence_ids": ["ev1"],
                        "confidence": 0.89,
                        "rationale": "Many failures from one IP",
                    }
                ],
                "supporting_evidence": ["ev1"],
                "missing_evidence": ["Confirm whether a successful login followed"],
            }
        ],
    }


def analyst():
    return {
        "agent": "incident_analyst",
        "title": "Possible SSH Account Compromise",
        "severity": "high",
        "confidence": 0.87,
        "risk_factors": ["Repeated failed authentication"],
        "evidence_ids": ["ev1"],
        "timeline_event_ids": ["e1", "e2"],
        "conclusion": "Possible account compromise",
        "conclusion_certainty": "possible",
        "evidence_sufficient": False,
        "limitations": ["No confirmed malicious command execution"],
    }


def advisor(**over):
    a = {
        "action_type": "investigate_account",
        "description": "Review account activity",
        "priority": "high",
        "requires_approval": True,
        "operational_risk": "low",
        "reason": "Validate login",
    }
    a.update(over)
    return {
        "agent": "response_advisor",
        "recommended_actions": [a],
        "do_not_execute": ["Do not disable accounts automatically"],
    }


def correlation():
    return {
        "agent": "correlation_agent",
        "candidate_incident": True,
        "correlations": [
            {
                "event_ids": ["e1", "e2"],
                "relationship": "same_source_and_username",
                "time_window_minutes": 15,
                "reason": "Same IP and account",
                "confidence": 0.98,
            }
        ],
    }


# ---- valid outputs pass
@pytest.mark.parametrize(
    "model,payload",
    [
        (LogAnalystOutput, log_analyst()),
        (CorrelationOutput, correlation()),
        (ThreatHunterOutput, hunter()),
        (IncidentAnalystOutput, analyst()),
        (ResponseAdvisorOutput, advisor()),
    ],
)
def test_valid_outputs_pass(model, payload):
    out = model.model_validate(payload)
    validate_references(out, EVENTS, EVIDENCE)


def test_registry_has_all_five_agents():
    assert set(AGENT_OUTPUT_MODELS) == {
        "log_analyst",
        "correlation_agent",
        "threat_hunter",
        "incident_analyst",
        "response_advisor",
    }


# ---- invalid outputs fail
def test_renamed_field_rejected():
    bad = log_analyst()
    bad["event_classifications"][0]["event_type"] = bad["event_classifications"][0].pop("classification")
    with pytest.raises(ValidationError):
        LogAnalystOutput.model_validate(bad)


def test_classification_outside_enum_rejected():
    bad = log_analyst()
    bad["event_classifications"][0]["classification"] = "web_attack"  # not in backend EventCategory
    with pytest.raises(ValidationError):
        LogAnalystOutput.model_validate(bad)


@pytest.mark.parametrize("value", [1.5, -0.1, 94])
def test_confidence_must_be_0_to_1(value):
    bad = log_analyst()
    bad["event_classifications"][0]["confidence"] = value
    with pytest.raises(ValidationError):
        LogAnalystOutput.model_validate(bad)


def test_empty_evidence_ids_rejected():
    bad = log_analyst()
    bad["event_classifications"][0]["evidence_ids"] = []
    with pytest.raises(ValidationError):
        LogAnalystOutput.model_validate(bad)


def test_bad_mitre_id_rejected():
    bad = hunter()
    bad["hypotheses"][0]["techniques"][0]["technique_id"] = "brute-force"
    with pytest.raises(ValidationError):
        ThreatHunterOutput.model_validate(bad)


def test_technique_requires_rationale():
    bad = hunter()
    del bad["hypotheses"][0]["techniques"][0]["rationale"]
    with pytest.raises(ValidationError):
        ThreatHunterOutput.model_validate(bad)


def test_requires_approval_false_rejected():
    with pytest.raises(ValidationError):
        ResponseAdvisorOutput.model_validate(advisor(requires_approval=False))


def test_old_risk_field_name_rejected():
    bad = advisor()
    bad["recommended_actions"][0]["risk"] = bad["recommended_actions"][0].pop("operational_risk")
    with pytest.raises(ValidationError):
        ResponseAdvisorOutput.model_validate(bad)


def test_priority_critical_rejected_immediate_ok():
    with pytest.raises(ValidationError):
        ResponseAdvisorOutput.model_validate(advisor(priority="critical"))
    ResponseAdvisorOutput.model_validate(advisor(priority="immediate"))


def test_llm_cannot_claim_confirmed():
    bad = analyst()
    bad["conclusion_certainty"] = "confirmed"
    with pytest.raises(ValidationError):
        IncidentAnalystOutput.model_validate(bad)


# ---- hallucinated references fail
def test_unknown_evidence_id_rejected():
    out = LogAnalystOutput.model_validate(log_analyst())
    with pytest.raises(UnknownReferenceError):
        validate_references(out, EVENTS, {"other"})


def test_unknown_timeline_event_rejected():
    out = IncidentAnalystOutput.model_validate(analyst())
    with pytest.raises(UnknownReferenceError):
        validate_references(out, {"e1"}, EVIDENCE)


# ---- input contract uses backend field names
def test_agent_input_uses_backend_names():
    AgentInput.model_validate(
        {
            "incident_id": "i1",
            "events": [
                {
                    "id": "e1",
                    "occurred_at": "2026-12-01T09:15:22Z",
                    "event_category": "authentication_failure",
                    "rule_id": "5710",
                    "rule_level": 10,
                    "rule_description": "SSH authentication failed",
                    "src_ip": "192.0.2.25",
                    "dst_ip": "192.0.2.10",
                    "username": "admin",
                }
            ],
            "evidence": [
                {
                    "id": "ev1",
                    "event_id": "e1",
                    "evidence_type": "failed_login_burst",
                    "description": "5 failed logins",
                    "artifact_data": {"count": 5},
                }
            ],
        }
    )
    with pytest.raises(ValidationError):  # blueprint-era names must be rejected
        AgentInput.model_validate(
            {
                "incident_id": "i1",
                "evidence": [],
                "events": [{"id": "e1", "timestamp": "x", "event_type": "other", "source_ip": "1.1.1.1"}],
            }
        )
