"""Tests for the Threat Hunter Agent."""

from ai.agents.threat_hunter import threat_hunter
from ai.schemas.outputs import (
    AgentInput,
    EventCategory,
    EventContext,
    EvidenceItem,
    ThreatHunterOutput,
)


def _event(i, category=EventCategory.authentication_failure, minute=None, user="admin"):
    m = i if minute is None else minute
    return EventContext(
        id=f"e{i}",
        occurred_at=f"2026-12-01T09:{m:02d}:00Z",
        event_category=category,
        rule_id="5710",
        rule_level=10,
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


def _run(events, evidence=None, correlated=None):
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
    return threat_hunter(
        AgentInput(incident_id="i1", events=events, evidence=ev, prior_outputs={"correlation_agent": corr})
    )


def _conf(result):
    return result.hypotheses[0].techniques[0].confidence


def test_valid_output_type():
    result = _run([_event(i) for i in range(3)])
    assert isinstance(result, ThreatHunterOutput) and result.agent == "threat_hunter"


def test_one_failure_is_not_brute_force():
    assert _run([_event(0)]).hypotheses == []


def test_two_failures_are_below_threshold():
    assert _run([_event(i) for i in range(2)]).hypotheses == []


def test_three_failures_produce_t1110_with_rationale():
    result = _run([_event(i) for i in range(3)])
    technique = result.hypotheses[0].techniques[0]
    assert technique.technique_id == "T1110"
    assert technique.rationale and technique.evidence_ids
    assert technique.confidence == 0.60


def test_confidence_is_computed_not_fixed():
    c3 = _conf(_run([_event(i) for i in range(3)]))
    c5 = _conf(_run([_event(i) for i in range(5)]))
    c50 = _conf(_run([_event(i) for i in range(50)]))
    assert c3 < c5 < c50 <= 0.92


def test_failures_only_never_claims_compromise():
    result = _run([_event(i) for i in range(5)])
    name = result.hypotheses[0].name.lower()
    assert "brute force" in name and "compromise" not in name
    assert any("successful login" in m.lower() for m in result.hypotheses[0].missing_evidence)


def test_failures_then_success_is_possible_compromise_unconfirmed():
    events = [_event(i) for i in range(5)]
    success = _event(99, EventCategory.authentication_success, minute=59)
    result = _run(
        events + [success], evidence=[_evidence(i) for i in range(5)], correlated=[e.id for e in events]
    )
    hyp = result.hypotheses[0]
    assert "compromise" in hyp.name.lower() and "unconfirmed" in hyp.name.lower()
    assert hyp.techniques[0].technique_id == "T1110"
    assert not any("whether a successful login followed" in m.lower() for m in hyp.missing_evidence)


def test_success_before_failures_does_not_count():
    events = [_event(i, minute=10 + i) for i in range(5)]
    early = _event(99, EventCategory.authentication_success, minute=1)
    result = _run(
        events + [early], evidence=[_evidence(i) for i in range(5)], correlated=[e.id for e in events]
    )
    assert "compromise" not in result.hypotheses[0].name.lower()


def test_unlinked_evidence_is_never_used():
    events = [_event(i) for i in range(3)]
    stray = EvidenceItem(
        id="ev-stray", event_id="zzz", evidence_type="x", description="unrelated", artifact_data={}
    )
    assert _run(events, evidence=[stray]).hypotheses == []
    result = _run(events, evidence=[_evidence(0), stray])
    assert "ev-stray" not in result.hypotheses[0].techniques[0].evidence_ids


def test_no_correlations():
    result = threat_hunter(
        AgentInput(
            incident_id="i1",
            events=[],
            evidence=[],
            prior_outputs={
                "correlation_agent": {
                    "agent": "correlation_agent",
                    "correlations": [],
                    "candidate_incident": False,
                }
            },
        )
    )
    assert result.hypotheses == []
