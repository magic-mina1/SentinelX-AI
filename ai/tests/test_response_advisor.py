"""Tests for the Response Advisor agent."""

from ai.agents.incident_analyst import incident_analyst
from ai.agents.response_advisor import DO_NOT_EXECUTE, response_advisor
from ai.agents.threat_hunter import threat_hunter
from ai.schemas.outputs import (
    ActionType,
    AgentInput,
    EventCategory,
    EventContext,
    EvidenceItem,
    ResponseAdvisorOutput,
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


def _chain(events, evidence=None, correlated=None):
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
    base = AgentInput(incident_id="i1", events=events, evidence=ev, prior_outputs={"correlation_agent": corr})
    hunter = threat_hunter(base).model_dump(mode="json")
    analysis = incident_analyst(
        AgentInput(
            incident_id="i1",
            events=events,
            evidence=ev,
            prior_outputs={"correlation_agent": corr, "threat_hunter": hunter},
        )
    ).model_dump(mode="json")
    return response_advisor(
        AgentInput(
            incident_id="i1",
            events=events,
            evidence=ev,
            prior_outputs={"correlation_agent": corr, "threat_hunter": hunter, "incident_analyst": analysis},
        )
    )


def _types(out):
    return {a.action_type for a in out.recommended_actions}


def test_valid_output_type():
    out = _chain([_event(i) for i in range(5)])
    assert isinstance(out, ResponseAdvisorOutput) and out.agent == "response_advisor"


def test_every_action_requires_approval():
    events = [_event(i) for i in range(5)]
    success = _event(99, EventCategory.authentication_success, minute=59)
    out = _chain(
        events + [success], evidence=[_evidence(i) for i in range(5)], correlated=[e.id for e in events]
    )
    assert out.recommended_actions
    assert all(a.requires_approval is True for a in out.recommended_actions)


def test_do_not_execute_always_present():
    out = _chain([_event(i) for i in range(5)])
    assert out.do_not_execute == DO_NOT_EXECUTE


def test_failures_only_has_no_password_reset_or_isolation():
    types = _types(_chain([_event(i) for i in range(5)]))
    assert ActionType.create_ticket in types
    assert ActionType.review_login_history in types
    assert ActionType.recommend_password_reset not in types
    assert ActionType.recommend_isolate_host not in types


def test_failures_only_recommends_block_ip_with_approval():
    out = _chain([_event(i) for i in range(5)])
    block = [a for a in out.recommended_actions if a.action_type == ActionType.recommend_block_ip]
    assert len(block) == 1 and block[0].requires_approval is True


def test_success_after_failures_adds_account_actions():
    events = [_event(i) for i in range(5)]
    success = _event(99, EventCategory.authentication_success, minute=59)
    types = _types(
        _chain(
            events + [success], evidence=[_evidence(i) for i in range(5)], correlated=[e.id for e in events]
        )
    )
    assert ActionType.investigate_account in types
    assert ActionType.recommend_password_reset in types
    assert ActionType.notify_soc in types


def test_no_hypothesis_still_returns_a_ticket():
    out = _chain([_event(i) for i in range(2)])
    assert _types(out) == {ActionType.create_ticket}


def test_isolation_only_with_privilege_escalation_and_probable():
    events = [_event(i) for i in range(3)] + [_event(50, EventCategory.privilege_escalation, level=12)]
    out = _chain(events, evidence=[_evidence(i) for i in (0, 1, 2, 50)])
    assert ActionType.recommend_isolate_host in _types(out)


def test_missing_prior_outputs_do_not_crash():
    out = response_advisor(AgentInput(incident_id="i1", events=[], evidence=[], prior_outputs={}))
    assert _types(out) == {ActionType.create_ticket}
    assert out.do_not_execute
