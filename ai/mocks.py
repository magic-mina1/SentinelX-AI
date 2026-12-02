"""
Mock agent implementations STRICTLY FOR ORCHESTRATION TESTING.

Do NOT use these in production. Real agent implementations belong to:
  - Log Analyst: Anton Hanna
  - Correlation Engine: Ayman
  - Threat Hunter: Armia Ayman
  - Incident Analyst: Ayman
  - Response Advisor: Armia Ayman
"""
from __future__ import annotations

from typing import Any

from ai.interfaces import AgentRegistry
from ai.schemas.outputs import AgentInput


def mock_log_analyst(agent_input: AgentInput) -> dict[str, Any]:
    """Test-only mock returning contract-valid LogAnalystOutput citing input IDs."""
    evidence_ids = [ev.id for ev in agent_input.evidence[:1]]
    classifications = [
        {
            "event_id": ev.id,
            "classification": (
                ev.event_category.value if ev.event_category is not None else "other"
            ),
            "reason": f"Mock classification for rule {ev.rule_id}",
            "evidence_ids": evidence_ids,
            "confidence": 0.9,
        }
        for ev in agent_input.events
    ]
    return {
        "agent": "log_analyst",
        "event_classifications": classifications,
        "summary": f"Classified {len(classifications)} event(s) in test run.",
        "uncertainties": [],
    }


def mock_correlation_agent(agent_input: AgentInput) -> dict[str, Any]:
    """Test-only mock returning contract-valid CorrelationOutput."""
    event_ids = [ev.id for ev in agent_input.events]
    if len(event_ids) < 2:
        return {
            "agent": "correlation_agent",
            "correlations": [],
            "candidate_incident": False,
        }
    return {
        "agent": "correlation_agent",
        "correlations": [
            {
                "event_ids": event_ids[:2],
                "relationship": "same_source_ip",
                "time_window_minutes": 15,
                "reason": "Mock correlation across shared source IP.",
                "confidence": 0.92,
            }
        ],
        "candidate_incident": True,
    }


def mock_threat_hunter(agent_input: AgentInput) -> dict[str, Any]:
    """Test-only mock returning contract-valid ThreatHunterOutput."""
    evidence_ids = [ev.id for ev in agent_input.evidence[:1]]
    return {
        "agent": "threat_hunter",
        "hypotheses": [
            {
                "name": "Possible SSH brute-force activity",
                "techniques": [
                    {
                        "technique_id": "T1110",
                        "technique_name": "Brute Force",
                        "tactic": "Credential Access",
                        "evidence_ids": evidence_ids,
                        "confidence": 0.88,
                        "rationale": "Repeated authentication failures from shared source.",
                    }
                ],
                "supporting_evidence": evidence_ids,
                "missing_evidence": [],
            }
        ],
    }


def make_mock_incident_analyst(*, evidence_sufficient: bool = True):
    """Factory for test-only IncidentAnalyst mock with configurable sufficiency."""

    def _mock_incident_analyst(agent_input: AgentInput) -> dict[str, Any]:
        evidence_ids = [ev.id for ev in agent_input.evidence[:1]]
        timeline_ids = [ev.id for ev in agent_input.events]
        return {
            "agent": "incident_analyst",
            "title": "Suspected SSH Brute Force Activity",
            "severity": "high",
            "confidence": 0.85 if evidence_sufficient else 0.45,
            "risk_factors": ["Repeated failed SSH authentication attempts"],
            "evidence_ids": evidence_ids,
            "timeline_event_ids": timeline_ids,
            "conclusion": "Possible credential access attempt observed in telemetry.",
            "conclusion_certainty": "probable" if evidence_sufficient else "possible",
            "evidence_sufficient": evidence_sufficient,
            "limitations": [] if evidence_sufficient else ["Missing post-auth telemetry"],
        }

    return _mock_incident_analyst


def mock_response_advisor(agent_input: AgentInput) -> dict[str, Any]:
    """Test-only mock returning contract-valid ResponseAdvisorOutput."""
    return {
        "agent": "response_advisor",
        "recommended_actions": [
            {
                "action_type": "investigate_account",
                "description": "Review login history for targeted account.",
                "priority": "high",
                "requires_approval": True,
                "operational_risk": "low",
                "reason": "Confirm whether any authentication succeeded.",
            }
        ],
        "do_not_execute": [
            "Do not disable accounts automatically",
            "Do not block IP without human approval",
        ],
    }


def build_mock_registry(*, evidence_sufficient: bool = True) -> AgentRegistry:
    """Create an ``AgentRegistry`` populated with test-only mocks."""
    return AgentRegistry(
        log_analyst=mock_log_analyst,
        correlation_agent=mock_correlation_agent,
        threat_hunter=mock_threat_hunter,
        incident_analyst=make_mock_incident_analyst(evidence_sufficient=evidence_sufficient),
        response_advisor=mock_response_advisor,
    )
