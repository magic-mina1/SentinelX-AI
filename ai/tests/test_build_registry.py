"""Tests for build_registry() and the deterministic Log Analyst fallback."""

from ai.agents import build_registry
from ai.agents.log_analyst_fallback import FALLBACK_LABEL, log_analyst_fallback
from ai.interfaces import REQUIRED_AGENTS
from ai.schemas.outputs import (
    AgentInput,
    EventCategory,
    EventContext,
    EvidenceItem,
    LogAnalystOutput,
)


def _event(i, category=EventCategory.authentication_failure):
    return EventContext(
        id=f"e{i}",
        occurred_at=f"2026-12-01T09:{i:02d}:00Z",
        event_category=category,
        rule_id="5710",
        rule_level=10,
        rule_description="SSH event",
        src_ip="192.0.2.25",
        username="admin",
    )


def _evidence(i):
    return EvidenceItem(
        id=f"ev{i}",
        event_id=f"e{i}",
        evidence_type="failed_login_burst",
        description="Failed SSH login",
        artifact_data={},
    )


def test_build_registry_registers_all_five_agents():
    registry = build_registry()
    assert registry.missing_agents() == []
    assert set(REQUIRED_AGENTS) == {n for n in REQUIRED_AGENTS if registry.has(n)}


def test_registry_without_llm_uses_fallback():
    assert build_registry().get("log_analyst") is log_analyst_fallback


def test_fallback_classifies_from_backend_category_only():
    out = log_analyst_fallback(
        AgentInput(incident_id="i1", events=[_event(0), _event(1)], evidence=[_evidence(0), _evidence(1)])
    )
    assert isinstance(out, LogAnalystOutput)
    assert {c.classification for c in out.event_classifications} == {EventCategory.authentication_failure}


def test_fallback_labels_itself_as_non_ai():
    out = log_analyst_fallback(AgentInput(incident_id="i1", events=[_event(0)], evidence=[_evidence(0)]))
    assert FALLBACK_LABEL in out.summary
    assert all(FALLBACK_LABEL in c.reason for c in out.event_classifications)


def test_fallback_never_invents_evidence_ids():
    evidence = [_evidence(0)]
    out = log_analyst_fallback(AgentInput(incident_id="i1", events=[_event(0)], evidence=evidence))
    allowed = {e.id for e in evidence}
    assert all(set(c.evidence_ids) <= allowed for c in out.event_classifications)


def test_event_without_evidence_is_not_classified_but_reported():
    out = log_analyst_fallback(
        AgentInput(incident_id="i1", events=[_event(0), _event(1)], evidence=[_evidence(0)])
    )
    assert [c.event_id for c in out.event_classifications] == ["e0"]
    assert any("e1" in u for u in out.uncertainties)


def test_event_without_category_is_labeled_other_with_uncertainty():
    event = EventContext(
        id="e0",
        occurred_at="2026-12-01T09:00:00Z",
        event_category=None,
        rule_id="1",
        rule_level=3,
        rule_description="unknown",
    )
    out = log_analyst_fallback(AgentInput(incident_id="i1", events=[event], evidence=[_evidence(0)]))
    assert out.event_classifications[0].classification == EventCategory.other
    assert any("no category" in u for u in out.uncertainties)


def test_no_events_returns_empty_valid_output():
    out = log_analyst_fallback(AgentInput(incident_id="i1", events=[], evidence=[]))
    assert out.event_classifications == []
