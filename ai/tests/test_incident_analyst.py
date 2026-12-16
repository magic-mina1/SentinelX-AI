"""Tests for the Incident Analyst agent and the risk engine."""

import pytest

from ai.agents.incident_analyst import incident_analyst
from ai.agents.threat_hunter import threat_hunter
from ai.risk_engine import compute_risk, severity_from_score
from ai.schemas.outputs import (
    AgentInput,
    Certainty,
    EventCategory,
    EventContext,
    EvidenceItem,
    IncidentAnalystOutput,
)


def _event(i, category=EventCategory.authentication_failure, minute=None, user="admin", level=10):
    m = i if minute is None else minute
    return EventContext(
        id=f"e{i}",
        occurred_at=f"2026-12-01T09:{m:02d}:00Z",
        event_category=category,
        rule_id="5710",
        rule_level=level,
        rule_description="SSH event",
        src_ip="192.0.2.25",
        dst_ip="192.0.2.10",
        username=user,
    )


def _evidence(i):
    return EvidenceItem(
        id=f"ev{i}",
        event_id=f"e{i}",
        evidence_type="failed_login_burst",
        description="Failed SSH login",
        artifact_data={},
    )


def _pipeline(events, evidence=None, correlated=None):
    ids = correlated if correlated is not None else [e.id for e in events]
    corr = {
        "agent": "correlation_agent",
        "correlations": [
            {
                "event_ids": ids,
                "relationship": "same_source_and_username",
                "time_window_minutes": 60,
                "reason": "same ip and account",
                "confidence": 0.95,
            }
        ],
        "candidate_incident": True,
    }
    ev = evidence if evidence is not None else [_evidence(i) for i in range(len(events))]
    hunter = threat_hunter(
        AgentInput(incident_id="i1", events=events, evidence=ev, prior_outputs={"correlation_agent": corr})
    )
    return incident_analyst(
        AgentInput(
            incident_id="i1",
            events=events,
            evidence=ev,
            prior_outputs={"correlation_agent": corr, "threat_hunter": hunter.model_dump(mode="json")},
        )
    )


# ---------------------------------------------------------------- risk engine
def test_risk_matches_documented_examples():
    failures = [_event(i) for i in range(5)]
    base = compute_risk(failures, failures)
    assert base.score == 40 and base.severity == "medium"
    success = _event(99, EventCategory.authentication_success, minute=59)
    with_success = compute_risk(failures, failures + [success])
    assert with_success.score == 65 and with_success.severity == "high"


def test_risk_is_explainable_sum_of_factors():
    failures = [_event(i) for i in range(5)]
    result = compute_risk(failures, failures)
    assert sum(f.points for f in result.factors) == result.score


def test_below_threshold_failures_get_no_failure_points():
    failures = [_event(i) for i in range(2)]
    names = [f.name for f in compute_risk(failures, failures).factors]
    assert "failed_logins" not in names


def test_risk_is_capped_at_100_and_critical():
    failures = [_event(i, user="admin" if i % 2 else "root", level=16) for i in range(10)]
    priv = _event(20, EventCategory.privilege_escalation, level=16)
    success = _event(99, EventCategory.authentication_success, minute=59)
    result = compute_risk(failures + [priv], failures + [priv, success])
    assert result.score == 100 and result.severity == "critical"


@pytest.mark.parametrize(
    "score,expected",
    [(0, "low"), (34, "low"), (35, "medium"), (64, "medium"), (65, "high"), (84, "high"), (85, "critical")],
)
def test_severity_boundaries(score, expected):
    assert severity_from_score(score) == expected


# ---------------------------------------------------------------- agent
def test_failures_only_is_possible_and_never_claims_compromise():
    out = _pipeline([_event(i) for i in range(5)])
    assert isinstance(out, IncidentAnalystOutput)
    assert out.severity.value == "medium"
    assert out.conclusion_certainty == Certainty.possible
    assert out.evidence_sufficient is True
    assert "compromise" not in out.conclusion.lower()
    assert "compromise" not in out.title.lower()


def test_failures_then_success_is_high_but_unconfirmed():
    events = [_event(i) for i in range(5)]
    success = _event(99, EventCategory.authentication_success, minute=59)
    out = _pipeline(
        events + [success], evidence=[_evidence(i) for i in range(5)], correlated=[e.id for e in events]
    )
    assert out.severity.value == "high"
    assert out.conclusion_certainty == Certainty.possible
    assert "unconfirmed" in out.title.lower()


def test_no_hypothesis_is_unknown_and_insufficient():
    out = _pipeline([_event(i) for i in range(2)])
    assert out.conclusion_certainty == Certainty.unknown
    assert out.evidence_sufficient is False
    assert out.evidence_ids and out.timeline_event_ids


def test_probable_needs_multiple_signals():
    events = [_event(i) for i in range(3)] + [_event(50, EventCategory.privilege_escalation, level=12)]
    out = _pipeline(events, evidence=[_evidence(i) for i in (0, 1, 2, 50)])
    assert out.conclusion_certainty == Certainty.probable


def test_evidence_ids_come_only_from_input():
    events = [_event(i) for i in range(5)]
    evidence = [_evidence(i) for i in range(5)]
    out = _pipeline(events, evidence=evidence)
    assert set(out.evidence_ids) <= {e.id for e in evidence}


def test_timeline_is_chronological():
    events = [_event(i, minute=10 - i) for i in range(5)]
    out = _pipeline(events)
    assert out.timeline_event_ids == ["e4", "e3", "e2", "e1", "e0"]


def test_risk_factors_always_present():
    out = _pipeline([_event(i) for i in range(3)])
    assert out.risk_factors and out.risk_factors[0].startswith("Risk score")


def test_no_events_raises():
    with pytest.raises(ValueError):
        incident_analyst(AgentInput(incident_id="i1", events=[], evidence=[], prior_outputs={}))


def test_no_evidence_raises():
    with pytest.raises(ValueError):
        _pipeline([_event(i) for i in range(3)], evidence=[])
