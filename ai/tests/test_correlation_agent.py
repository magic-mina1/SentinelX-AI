
import pytest
from datetime import datetime, timezone, timedelta

from ai.schemas.outputs import (
    AgentInput,
    EventContext,
    Relationship,
)
from ai.contracts.agents.correlation_agent import correlation_agent


def make_event(
    event_id,
    minutes=0,
    src_ip=None,
    dst_ip=None,
    username=None,
    agent_id="agent-1",
):
    timestamp = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
    timestamp += timedelta(minutes=minutes)

    return EventContext(
        id=event_id,
        occurred_at=timestamp.isoformat(),
        rule_id="test-rule",
        rule_level=5,
        rule_description="Test security event",
        src_ip=src_ip,
        dst_ip=dst_ip,
        username=username,
        agent_id=agent_id,
    )


def make_input(events):
    return AgentInput(
        incident_id="incident-001",
        events=events,
        evidence=[],
        prior_outputs={},
    )


def test_same_source_ip():
    events = [
        make_event("event-1", src_ip="192.168.1.10"),
        make_event("event-2", minutes=5, src_ip="192.168.1.10"),
    ]

    result = correlation_agent(make_input(events))

    assert result.candidate_incident is True
    assert len(result.correlations) == 1
    assert result.correlations[0].relationship == Relationship.same_source_ip


def test_same_username():
    events = [
        make_event("event-1", username="admin"),
        make_event("event-2", minutes=3, username="admin"),
    ]

    result = correlation_agent(make_input(events))

    assert result.candidate_incident is True
    assert result.correlations[0].relationship == Relationship.same_username


def test_same_source_and_username():
    events = [
        make_event(
            "event-1",
            src_ip="10.0.0.1",
            username="admin",
        ),
        make_event(
            "event-2",
            minutes=2,
            src_ip="10.0.0.1",
            username="admin",
        ),
    ]

    result = correlation_agent(make_input(events))

    assert (
        result.correlations[0].relationship
        == Relationship.same_source_and_username
    )


def test_same_agent():
    events = [
        make_event("event-1", agent_id="agent-5"),
        make_event("event-2", minutes=4, agent_id="agent-5"),
    ]

    result = correlation_agent(make_input(events))

    assert result.candidate_incident is True
    assert result.correlations[0].relationship == Relationship.same_agent


def test_ordered_sequence():
    events = [
        make_event("event-1", dst_ip="10.0.0.5", agent_id="agent-1"),
        make_event(
            "event-2",
            minutes=5,
            src_ip="10.0.0.5",
            agent_id="agent-2",
        ),
    ]

    result = correlation_agent(make_input(events))

    assert result.candidate_incident is True
    assert result.correlations[0].relationship == Relationship.ordered_sequence


def test_events_outside_24_hours():
    events = [
        make_event("event-1", minutes=0, src_ip="10.0.0.1"),
        make_event("event-2", minutes=1500, src_ip="10.0.0.1"),
    ]

    result = correlation_agent(make_input(events))

    assert result.candidate_incident is False
    assert len(result.correlations) == 0


def test_unrelated_events():
    events = [
        make_event(
            "event-1",
            src_ip="10.0.0.1",
            username="user1",
            agent_id="agent-1",
        ),
        make_event(
            "event-2",
            src_ip="10.0.0.2",
            username="user2",
            agent_id="agent-2",
        ),
    ]

    result = correlation_agent(make_input(events))

    assert result.candidate_incident is False
    assert len(result.correlations) == 0


def test_empty_events():
    result = correlation_agent(make_input([]))

    assert result.candidate_incident is False
    assert result.correlations == []


def test_output_confidence_range():
    events = [
        make_event("event-1", src_ip="10.0.0.1"),
        make_event("event-2", minutes=5, src_ip="10.0.0.1"),
    ]

    result = correlation_agent(make_input(events))

    for correlation in result.correlations:
        assert 0.0 <= correlation.confidence <= 1.0

