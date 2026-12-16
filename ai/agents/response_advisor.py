"""Response Advisor Agent - deterministic, policy-checked response plan.

Contract: (AgentInput) -> ResponseAdvisorOutput
Policy basis: NIST SP 800-61 (detection/analysis, containment recommendations).
Every action requires human approval. Nothing here executes anything.
"""
from __future__ import annotations

from typing import Any

from ai.schemas.outputs import (
    ActionType,
    AgentInput,
    EventCategory,
    OperationalRisk,
    Priority,
    RecommendedAction,
    ResponseAdvisorOutput,
)

DO_NOT_EXECUTE = [
    "Do not disable accounts automatically",
    "Do not block IPs without analyst approval",
    "Do not isolate hosts without analyst approval",
    "Do not execute any command on company systems from this plan",
]

SEVERITY_PRIORITY = {
    "low": Priority.low,
    "medium": Priority.medium,
    "high": Priority.high,
    "critical": Priority.immediate,
}


def _as_dict(value: Any) -> dict[str, Any]:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value if isinstance(value, dict) else {}


def _enum_value(value: Any) -> str:
    return str(value.value if hasattr(value, "value") else value)


def _has_category(events: list[Any], category: EventCategory) -> bool:
    for e in events:
        cat = getattr(e, "event_category", None)
        if cat is not None and _enum_value(cat) == category.value:
            return True
    return False


def _action(
    action_type: ActionType,
    description: str,
    priority: Priority,
    risk: OperationalRisk,
    reason: str,
) -> RecommendedAction:
    return RecommendedAction(
        action_type=action_type,
        description=description,
        priority=priority,
        requires_approval=True,
        operational_risk=risk,
        reason=reason,
    )


def response_advisor(agent_input: AgentInput) -> ResponseAdvisorOutput:
    analysis = _as_dict(agent_input.prior_outputs.get("incident_analyst", {}))
    hunter = _as_dict(agent_input.prior_outputs.get("threat_hunter", {}))

    severity = _enum_value(analysis.get("severity", "low"))
    certainty = _enum_value(analysis.get("conclusion_certainty", "unknown"))
    base_priority = SEVERITY_PRIORITY.get(severity, Priority.low)

    hypotheses = [_as_dict(h) for h in hunter.get("hypotheses", [])]
    technique_ids = {
        t.get("technique_id") for h in hypotheses for t in h.get("techniques", [])
    }
    hypothesis_names = " ".join(h.get("name", "") for h in hypotheses).lower()
    success_after_failures = "account compromise" in hypothesis_names
    has_brute_force = "T1110" in technique_ids
    has_priv_esc = (
        "T1068" in technique_ids
        or _has_category(agent_input.events, EventCategory.privilege_escalation)
    )

    actions: list[RecommendedAction] = [
        _action(
            ActionType.create_ticket,
            "Open a tracking ticket for this incident with the evidence references.",
            base_priority,
            OperationalRisk.low,
            "Document the incident for analyst follow-up (NIST 800-61 detection and analysis).",
        )
    ]

    if severity in ("high", "critical"):
        actions.append(
            _action(
                ActionType.notify_soc,
                "Notify the SOC team about this incident.",
                base_priority,
                OperationalRisk.low,
                f"Severity is {severity}; the team should be aware.",
            )
        )

    if hypotheses:
        actions.append(
            _action(
                ActionType.review_login_history,
                "Review login history for the affected account and source IP.",
                Priority.high if success_after_failures else Priority.medium,
                OperationalRisk.low,
                "Establish whether the activity is malicious or legitimate.",
            )
        )

    if success_after_failures or certainty == "probable":
        actions.append(
            _action(
                ActionType.investigate_account,
                "Investigate recent activity of the affected account after review by an analyst.",
                Priority.high,
                OperationalRisk.low,
                "A successful login followed the failures or multiple signals agree; not confirmed as malicious.",
            )
        )

    if success_after_failures:
        actions.append(
            _action(
                ActionType.recommend_password_reset,
                "Consider a password reset for the affected account if the login is not verified as legitimate.",
                Priority.high,
                OperationalRisk.medium,
                "Limits exposure if the account was compromised; requires analyst approval.",
            )
        )

    if has_brute_force and severity in ("medium", "high", "critical"):
        actions.append(
            _action(
                ActionType.recommend_block_ip,
                "Consider blocking the source IP at the perimeter after analyst review.",
                Priority.medium,
                OperationalRisk.medium,
                "Repeated authentication failures from one source; blocking may affect legitimate users.",
            )
        )

    if has_priv_esc and certainty == "probable":
        actions.append(
            _action(
                ActionType.recommend_isolate_host,
                "Consider isolating the host for containment after analyst review.",
                Priority.immediate,
                OperationalRisk.high,
                "Privilege escalation with corroborating signals; isolation is disruptive.",
            )
        )

    return ResponseAdvisorOutput(
        agent="response_advisor",
        recommended_actions=actions,
        do_not_execute=list(DO_NOT_EXECUTE),
    )