"""Tests for identical-event grouping."""

from app.integrations.event_grouping import (
    expand_output,
    group_events,
    merge_outputs,
    split_batches,
)

from ai.schemas.outputs import AgentInput, EventClassification, LogAnalystOutput


def _input(usernames):
    return AgentInput(
        incident_id="inc-1",
        events=[
            {
                "id": f"ev-{i}",
                "occurred_at": f"2026-12-07T10:00:0{i}Z",
                "rule_id": "5710",
                "rule_level": 10,
                "rule_description": "sshd: authentication failure",
                "username": name,
            }
            for i, name in enumerate(usernames)
        ],
        evidence=[
            {
                "id": f"evd-{i}",
                "event_id": f"ev-{i}",
                "evidence_type": "security_event",
                "description": "sshd: authentication failure",
                "artifact_data": {"username": name},
            }
            for i, name in enumerate(usernames)
        ],
    )


def test_only_identical_events_are_grouped():
    reduced, groups = group_events(_input(["admin", "admin", "root", "admin"]))
    assert [e.id for e in reduced.events] == ["ev-0", "ev-2"]
    assert [e.id for e in reduced.evidence] == ["evd-0", "evd-2"]
    assert groups == {"ev-0": ["ev-0", "ev-1", "ev-3"], "ev-2": ["ev-2"]}


def test_expansion_classifies_every_event_with_its_own_evidence():
    original = _input(["admin", "admin", "root", "admin"])
    _, groups = group_events(original)
    output = LogAnalystOutput(
        agent="log_analyst",
        summary="summary",
        uncertainties=[],
        event_classifications=[
            EventClassification(
                event_id=f"ev-{i}",
                classification="authentication_failure",
                reason="failed login",
                evidence_ids=[f"evd-{i}"],
                confidence=0.9,
            )
            for i in (0, 2)
        ],
    )
    result = expand_output(output, original, groups)
    assert [(c.event_id, c.evidence_ids) for c in result.event_classifications] == [
        (f"ev-{i}", [f"evd-{i}"]) for i in range(4)
    ]


def test_batches_cover_every_event_and_results_merge():
    reduced, _ = group_events(_input([f"user{i}" for i in range(9)]))
    batches = split_batches(reduced)
    assert [len(b.events) for b in batches] == [4, 4, 1]
    assert [len(b.evidence) for b in batches] == [4, 4, 1]
    outputs = [
        LogAnalystOutput(
            agent="log_analyst", summary=f"part {i}", uncertainties=["same"], event_classifications=[]
        )
        for i in range(2)
    ]
    merged = merge_outputs(outputs)
    assert merged.summary == "part 0 part 1"
    assert merged.uncertainties == ["same"]
