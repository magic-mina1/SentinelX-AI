"""Reviewed defensive SOC notes, selected from normalized event categories."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class SOCReference:
    id: str
    title: str
    url: str
    guidance: str


INCIDENT_RESPONSE = SOCReference(
    "nist-ir",
    "NIST SP 800-61 Rev. 3",
    "https://csrc.nist.gov/pubs/sp/800/61/r3/final",
    "Treat detection, response, and recovery as connected processes. Record the evidence "
    "behind the triage decision and identify additional observations needed to resolve uncertainty.",
)
SIGMA = SOCReference(
    "sigma-rules",
    "SigmaHQ detection rules",
    "https://sigmahq.io/docs/basics/rules.html",
    "Check that the rule matches the actual log source and fields. Consider its documented "
    "false positives before treating a match as a finding.",
)
HUNTING = SOCReference(
    "otrf-hunt",
    "OTRF Threat Hunter Playbook",
    "https://threathunterplaybook.com/",
    "Start from a testable hypothesis and identify the telemetry needed to confirm or rule it out. "
    "Compare suspicious observations against normal activity for the affected host and account.",
)
AUTHENTICATION = SOCReference(
    "mitre-t1110",
    "MITRE ATT&CK T1110",
    "https://attack.mitre.org/techniques/T1110/",
    "Review repeated authentication failures across the source, account, host, and time window. "
    "A failure burst alone does not establish that an account was accessed. Verify a subsequent "
    "successful login and any related session evidence before escalating confidence.",
)


def retrieve_soc_references(categories: Iterable[str | None]) -> list[SOCReference]:
    observed = set(categories)
    if observed & {"authentication_failure", "authentication_success"}:
        return [AUTHENTICATION, HUNTING, INCIDENT_RESPONSE]
    if observed - {None, "other"}:
        return [SIGMA, HUNTING, INCIDENT_RESPONSE]
    return [INCIDENT_RESPONSE]


def render_reference_context(references: list[SOCReference]) -> str:
    notes = "\n".join(f"[{item.id}] {item.title}: {item.guidance}" for item in references)
    return (
        "Use these reviewed SOC references when applicable. Mention the relevant reference IDs "
        "in the summary and distinguish reference guidance from observations in the supplied "
        "telemetry. Use only telemetry evidence IDs in evidence_ids. Report uncertainty where "
        f"observations are missing.\n\nReviewed SOC references:\n{notes}"
    )
