"""TEST ORACLE ONLY - not production agents.

A tiny deterministic registry that satisfies the scenario conformance checks. It proves the
scenarios are achievable and lets the harness test itself. Real agents (ai/agents/*) must pass the
same checks, see test_scenarios.py. Like ai/mocks.py, never import this from production code.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from ai.interfaces import AgentRegistry
from ai.schemas.outputs import AgentInput, EventContext

BRUTE_FORCE_MIN_FAILURES = 5


def _when(event: EventContext) -> datetime:
    return datetime.fromisoformat(event.occurred_at.replace("Z", "+00:00"))


def _category(event: EventContext) -> str:
    return event.event_category.value if event.event_category else "other"


def _evidence_for(agent_input: AgentInput, event_ids: set[str]) -> list[str]:
    ids = [ev.id for ev in agent_input.evidence if ev.event_id in event_ids]
    if not ids:
        ids = [ev.id for ev in agent_input.evidence]
    if not ids:
        raise ValueError("no evidence available to cite")
    return ids


def _actors(agent_input: AgentInput) -> dict[tuple[str | None, str | None], list[EventContext]]:
    grouped: dict[tuple[str | None, str | None], list[EventContext]] = defaultdict(list)
    for event in sorted(agent_input.events, key=_when):
        grouped[(event.src_ip, event.username)].append(event)
    return grouped


def log_analyst(agent_input: AgentInput) -> dict[str, Any]:
    return {
        "agent": "log_analyst",
        "event_classifications": [
            {
                "event_id": e.id,
                "classification": _category(e),
                "reason": f"Wazuh rule {e.rule_id}: {e.rule_description}"[:900],
                "evidence_ids": _evidence_for(agent_input, {e.id})[:1],
                "confidence": 0.8,
            }
            for e in agent_input.events
        ],
        "summary": f"Classified {len(agent_input.events)} event(s) from Wazuh categories.",
        "uncertainties": [],
    }


def correlation_agent(agent_input: AgentInput) -> dict[str, Any]:
    correlations = []
    for (src_ip, username), events in _actors(agent_input).items():
        if len(events) < 2:
            continue
        span_minutes = max(1, int((_when(events[-1]) - _when(events[0])).total_seconds() // 60) + 1)
        correlations.append(
            {
                "event_ids": [e.id for e in events],
                "relationship": "same_source_and_username" if src_ip and username else "same_agent",
                "time_window_minutes": span_minutes,
                "reason": "Events share source address and account within a short window.",
                "confidence": 0.9,
            }
        )
    return {
        "agent": "correlation_agent",
        "correlations": correlations,
        "candidate_incident": bool(correlations),
    }


def threat_hunter(agent_input: AgentInput) -> dict[str, Any]:
    hypotheses = []
    for (src_ip, username), events in _actors(agent_input).items():
        failures = [e for e in events if _category(e) == "authentication_failure"]
        if len(failures) < BRUTE_FORCE_MIN_FAILURES:
            continue
        later_successes = [
            e for e in events if _category(e) == "authentication_success" and _when(e) > _when(failures[-1])
        ]
        failure_evidence = _evidence_for(agent_input, {e.id for e in failures})
        hypotheses.append(
            {
                "name": "Possible brute force against one account",
                "techniques": [
                    {
                        "technique_id": "T1110",
                        "technique_name": "Brute Force",
                        "tactic": "Credential Access",
                        "evidence_ids": failure_evidence,
                        "confidence": 0.75,
                        "rationale": f"{len(failures)} failed logins from one source against one account.",
                    }
                ],
                "supporting_evidence": failure_evidence,
                "missing_evidence": ["No post-login activity is present in the telemetry"]
                if later_successes
                else ["Unknown whether a successful login followed the failed attempts"],
            }
        )
        if later_successes:
            success_evidence = _evidence_for(agent_input, {e.id for e in later_successes})
            hypotheses.append(
                {
                    "name": "Possible use of a valid account after failed attempts",
                    "techniques": [
                        {
                            "technique_id": "T1078",
                            "technique_name": "Valid Accounts",
                            "tactic": "Initial Access",
                            "evidence_ids": success_evidence,
                            "confidence": 0.6,
                            "rationale": "A login succeeded from the same source after repeated failures.",
                        }
                    ],
                    "supporting_evidence": success_evidence,
                    "missing_evidence": ["Whether the login was authorized"],
                }
            )
    return {"agent": "threat_hunter", "hypotheses": hypotheses}


def incident_analyst(agent_input: AgentInput) -> dict[str, Any]:
    hunt = agent_input.prior_outputs.get("threat_hunter", {})
    techniques = {t["technique_id"]: t for h in hunt.get("hypotheses", []) for t in h.get("techniques", [])}
    timeline = [e.id for e in sorted(agent_input.events, key=_when)]
    cited = (
        sorted({i for t in techniques.values() for i in t["evidence_ids"]})
        or _evidence_for(agent_input, set())[:1]
    )
    base = {
        "agent": "incident_analyst",
        "evidence_ids": cited,
        "timeline_event_ids": timeline,
        "evidence_sufficient": True,
    }
    if "T1110" in techniques and "T1078" in techniques:
        return {
            **base,
            "title": "Possible SSH account misuse after repeated failures",
            "severity": "high",
            "confidence": 0.7,
            "conclusion_certainty": "probable",
            "risk_factors": [
                "Repeated failed authentication",
                "Successful login after failures from the same source",
            ],
            "conclusion": "Repeated failed logins were followed by a successful login from the same source; "
            "account misuse is possible, but no malicious post-login activity was observed.",
            "limitations": [
                "No post-login activity in the telemetry",
                "Authorization of the login not verified",
            ],
        }
    if "T1110" in techniques:
        return {
            **base,
            "title": "Possible SSH brute-force attempt",
            "severity": "medium",
            "confidence": 0.65,
            "conclusion_certainty": "possible",
            "risk_factors": ["Repeated failed authentication from one source"],
            "conclusion": "Repeated failed SSH logins from one source were observed; "
            "it is not known whether any login succeeded.",
            "limitations": ["Successful-login status unknown"],
        }
    return {
        **base,
        "title": "No attack pattern identified",
        "severity": "low",
        "confidence": 0.5,
        "conclusion_certainty": "unknown",
        "risk_factors": ["No indicators of malicious activity"],
        "conclusion": "No attack pattern was identified in the provided telemetry.",
        "limitations": [],
    }


def response_advisor(agent_input: AgentInput) -> dict[str, Any]:
    severity = agent_input.prior_outputs.get("incident_analyst", {}).get("severity", "low")

    def action(kind: str, text: str, priority: str, risk: str) -> dict[str, Any]:
        return {
            "action_type": kind,
            "description": text,
            "priority": priority,
            "requires_approval": True,
            "operational_risk": risk,
            "reason": text,
        }

    actions: list[dict[str, Any]] = []
    if severity in ("high", "critical"):
        actions = [
            action("investigate_account", "Review activity of the targeted account", "high", "low"),
            action(
                "recommend_password_reset", "Consider resetting the account credentials", "high", "medium"
            ),
            action("create_ticket", "Open a follow-up ticket", "medium", "low"),
        ]
    elif severity == "medium":
        actions = [
            action("review_login_history", "Review login history for the targeted account", "medium", "low"),
            action("create_ticket", "Open a follow-up ticket", "medium", "low"),
        ]
    return {
        "agent": "response_advisor",
        "recommended_actions": actions,
        "do_not_execute": ["Do not disable accounts automatically", "Do not block IPs without approval"],
    }


def build_reference_registry() -> AgentRegistry:
    return AgentRegistry(
        log_analyst=log_analyst,
        correlation_agent=correlation_agent,
        threat_hunter=threat_hunter,
        incident_analyst=incident_analyst,
        response_advisor=response_advisor,
    )
