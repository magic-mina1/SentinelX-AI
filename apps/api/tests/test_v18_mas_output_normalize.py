"""Tests for v18: tolerant normalization of MAS enum-like model outputs."""

import pytest

from ai.mas.schemas import parse_agent_output


def _base_lead(**overrides):
    data = {
        "agent": "lead_soc_commander",
        "summary": "Summary",
        "verdict": "suspicious",
        "severity": "high",
        "prioritized_actions": [
            {
                "action_type": "contain_host",
                "priority": "high",
                "description": "Contain host",
                "requires_approval": True,
                "event_ids": [],
            }
        ],
        "cited_event_ids": [],
        "confidence": 0.8,
    }
    data.update(overrides)
    return data


def test_lead_verdict_severity_priority_synonyms() -> None:
    out = parse_agent_output(
        "lead_soc_commander",
        _base_lead(
            verdict="Likely Compromised",
            severity="SEVERE",
            prioritized_actions=[
                {
                    "action_type": "block_ip",
                    "priority": "urgent",
                    "description": "Block source IP",
                    "requires_approval": True,
                    "event_ids": [],
                }
            ],
        ),
    )
    assert out.verdict == "likely_compromise"
    assert out.severity == "high"
    assert out.prioritized_actions[0].priority == "immediate"


def test_risk_rating_and_technique_id_normalized() -> None:
    offensive = parse_agent_output(
        "offensive_pentest",
        {
            "agent": "offensive_pentest",
            "summary": "Assessment",
            "attack_paths": [],
            "validation_tests": [],
            "risk_rating": "Moderate",
            "cited_event_ids": [],
        },
    )
    assert offensive.risk_rating == "medium"

    mitre = parse_agent_output(
        "threat_intel_mitre",
        {
            "agent": "threat_intel_mitre",
            "summary": "Mapping",
            "techniques": [
                {
                    "technique_id": " t1110 ",
                    "technique_name": "Brute Force",
                    "tactic": "Credential Access",
                    "evidence_event_ids": ["e1"],
                    "rationale": "SSH failures",
                }
            ],
            "cited_event_ids": ["e1"],
        },
    )
    assert mitre.techniques[0].technique_id == "T1110"


def test_unknown_verdict_still_rejected() -> None:
    from ai.mas.schemas import MasSchemaError

    with pytest.raises(MasSchemaError):
        parse_agent_output("lead_soc_commander", _base_lead(verdict="totally_made_up"))
