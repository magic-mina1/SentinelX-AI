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


MITRE_CTI = SOCReference(
    "mitre-cti",
    "MITRE ATT&CK STIX data",
    "https://github.com/mitre/cti",
    "Use ATT&CK identifiers as a shared vocabulary for observed behavior. An ATT&CK mapping "
    "provides context and does not establish actor attribution or confirm an incident.",
)
HUNTING_INDEX = SOCReference(
    "hunt-reading",
    "Awesome Threat Detection and Hunting",
    "https://github.com/0x4D31/awesome-threat-detection",
    "Use the reading index to identify potentially relevant hunting references. Treat the "
    "index itself as a pointer and corroborate recommendations with telemetry and primary sources.",
)
RESPONSE_INDEX = SOCReference(
    "ir-reading",
    "Awesome Incident Response",
    "https://github.com/meirwah/awesome-incident-response",
    "Use the reference index for evidence collection, triage, and timeline reconstruction "
    "categories. Choose the evidence source based on the unanswered question and preserve provenance.",
)
DETECTION_VALIDATION = SOCReference(
    "atomic-validation",
    "Atomic Red Team detection validation",
    "https://github.com/redcanaryco/atomic-red-team",
    "Treat ATT&CK-mapped detection tests as coverage documentation. Separate test observations "
    "from production incident evidence and report any telemetry or detection coverage gaps.",
)


def retrieve_soc_references(categories: Iterable[str | None]) -> list[SOCReference]:
    observed = set(categories) - {None, "other"}
    references = [INCIDENT_RESPONSE, RESPONSE_INDEX]
    if observed:
        references.extend([SIGMA, HUNTING, HUNTING_INDEX, MITRE_CTI])
    if observed & {"authentication_failure", "authentication_success"}:
        references.insert(0, AUTHENTICATION)
    if observed & {"process_execution", "privilege_escalation", "malware_detection"}:
        references.insert(0, DETECTION_VALIDATION)
    return references


def render_reference_context(references: list[SOCReference]) -> str:
    notes = "\n".join(f"[{item.id}] {item.title}: {item.guidance}" for item in references)
    return (
        "Use these reviewed SOC references when applicable. Mention the relevant reference IDs "
        "in the summary and distinguish reference guidance from observations in the supplied "
        "telemetry. Use only telemetry evidence IDs in evidence_ids. Report uncertainty where "
        f"observations are missing.\n\nReviewed SOC references:\n{notes}"
    )
