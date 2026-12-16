"""Security helpers shared by the LLM transport and the agent error paths.

This module is intentionally dependency-free (standard library only) so it can
be imported by the lightweight ``ai`` package, the FastAPI backend, and tests
without pulling in HTTP clients or LangGraph.

Two responsibilities:

* ``validate_llm_base_url`` / ``resolve_llm_base_url`` enforce HTTPS-only,
  credential-free, public-address LLM endpoints (basic SSRF hardening). The
  check is static and offline: IP literals, obfuscated numeric forms, internal
  hostnames and known wildcard-DNS services are rejected. A determined
  attacker-controlled DNS name can still rebind at request time; deployments
  should pair this with egress filtering/DNS pinning at the network layer.
* ``sanitize_error_message`` redacts credentials and truncates error text
  before it can reach logs, ``errors`` or ``agent_errors``.
"""
from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable
from urllib.parse import urlsplit

OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1"

#: Free-tier / vendor-neutral OpenAI-compatible endpoints. ``LLM_BASE_URL``
#: may still override any preset explicitly.
PROVIDER_PRESETS: dict[str, str] = {
    "openai": OPENAI_DEFAULT_BASE_URL,
    "openrouter": "https://openrouter.ai/api/v1",
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "github": "https://models.inference.ai.azure.com",
}

PROVIDER_ALIASES: dict[str, str] = {
    "github-models": "github",
    "google": "gemini",
    "google-gemini": "gemini",
    "open-router": "openrouter",
}

SUPPORTED_PROVIDERS: frozenset[str] = frozenset(PROVIDER_PRESETS)

_BLOCKED_HOST_SUFFIXES: tuple[str, ...] = (
    ".localhost",
    ".local",
    ".internal",
    ".home.arpa",
    ".lan",
    ".corp",
    ".intranet",
    # Public wildcard-DNS services commonly used to smuggle private IPs into
    # otherwise valid hostnames (e.g. 127.0.0.1.nip.io).
    ".nip.io",
    ".sslip.io",
    ".xip.io",
    ".localtest.me",
    ".lvh.me",
    ".vcap.me",
    ".traefik.me",
)
_BLOCKED_HOSTNAMES: frozenset[str] = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata",
        "metadata.google.internal",
        "instance-data",
        "instance-data.ec2.internal",
    }
)

# Explicit belt-and-braces ranges. ``ipaddress.is_global`` already covers most
# of these, but metadata / carrier-grade NAT ranges deserve a direct check.
_BLOCKED_NETWORKS: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",   # carrier-grade NAT (includes some cloud metadata)
        "127.0.0.0/8",
        "169.254.0.0/16",  # link-local, includes 169.254.169.254
        "172.16.0.0/12",
        "192.0.0.0/24",
        "192.168.0.0/16",
        "198.18.0.0/15",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
        "ff00::/8",
    )
)

_HOST_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_NUMERIC_HOST_RE = re.compile(r"^(?:[0-9]+|0[xX][0-9a-fA-F]+|[0-9.]+)$")
_MIXED_NUMERIC_HOST_RE = re.compile(
    r"^(?:0[xX][0-9a-fA-F]+|[0-9]+)(?:\.(?:0[xX][0-9a-fA-F]+|[0-9]+))+$"
)
_MAX_HOST_LENGTH = 253


def _generic_url_error() -> ValueError:
    """Return a safe error that never echoes the configured URL or credentials."""

    return ValueError(
        "LLM_BASE_URL must be an https:// URL with a public hostname "
        "and without embedded credentials"
    )


def _is_blocked_ip(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    if any(address in network for network in _BLOCKED_NETWORKS):
        return True
    # Reject loopback/private/link-local/metadata/multicast/reserved/test nets.
    return not address.is_global


def _validate_hostname(hostname: str) -> None:
    host = hostname.rstrip(".").casefold()
    if not host or host in _BLOCKED_HOSTNAMES:
        raise _generic_url_error()
    if any(host.endswith(suffix) for suffix in _BLOCKED_HOST_SUFFIXES):
        raise _generic_url_error()

    # Reject legacy/obfuscated IPv4 literals (2130706433, 0x7f000001,
    # 0x7f.0.0.1, 127.1) before treating the value as a DNS name.
    if _NUMERIC_HOST_RE.fullmatch(host) or _MIXED_NUMERIC_HOST_RE.fullmatch(host):
        raise _generic_url_error()

    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError:
        raise _generic_url_error() from None
    if len(ascii_host) > _MAX_HOST_LENGTH:
        raise _generic_url_error()
    for label in ascii_host.split("."):
        if not _HOST_LABEL_RE.fullmatch(label):
            raise _generic_url_error()


def validate_llm_base_url(base_url: str) -> str:
    """Validate an LLM base URL and return it stripped, or raise ``ValueError``.

    Rejections are intentionally generic: the URL (and any userinfo) is never
    included in the exception, which may be logged or persisted.
    """

    raw = str(base_url or "").strip()
    if not raw:
        raise _generic_url_error()
    if any(ord(char) < 32 or char.isspace() or char == "\\" for char in raw):
        raise _generic_url_error()

    try:
        parts = urlsplit(raw)
        port = parts.port  # forces validation of malformed/out-of-range ports
    except ValueError:
        raise _generic_url_error() from None

    if parts.scheme.casefold() != "https":
        raise _generic_url_error()
    if not parts.hostname or parts.username or parts.password:
        raise _generic_url_error()
    if parts.query or parts.fragment:
        raise _generic_url_error()
    if port is not None and not (1 <= port <= 65535):
        raise _generic_url_error()

    host = parts.hostname.rstrip(".").casefold()
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        _validate_hostname(host)
    else:
        if _is_blocked_ip(address):
            raise _generic_url_error()

    return raw


def resolve_llm_base_url(provider: str, configured_base_url: str) -> str:
    """Resolve a supported provider preset or an explicit OpenAI-compatible URL.

    ``LLM_BASE_URL`` always wins when explicitly customised. To keep provider
    aliases ergonomic, selecting ``openrouter`` / ``groq`` / ``gemini`` /
    ``github`` while leaving the default OpenAI URL in place selects that
    provider's preset.
    """

    name = (provider or "openai").strip().casefold().replace("_", "-")
    name = PROVIDER_ALIASES.get(name, name)
    if name not in SUPPORTED_PROVIDERS:
        raise ValueError(
            "Unsupported LLM_PROVIDER; use openai, openrouter, groq, gemini, or github"
        )

    base = str(configured_base_url or "").strip()
    default_base = OPENAI_DEFAULT_BASE_URL.rstrip("/").casefold()
    if name != "openai" and (not base or base.rstrip("/").casefold() == default_base):
        base = PROVIDER_PRESETS[name]
    if not base:
        base = OPENAI_DEFAULT_BASE_URL

    return validate_llm_base_url(base)


# ---------------------------------------------------------------------------
# Secret redaction
# ---------------------------------------------------------------------------

_MAX_ERROR_LENGTH = 300

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-._~+/]+=*"), "Bearer [REDACTED]"),
    (re.compile(r"(?i)(authorization\s*[:=]\s*)(['\"]?)[^\s,'\";]+"), r"\1\2[REDACTED]"),
    (
        re.compile(
            r"(?i)((?:api[_-]?key|secret|token|password|passwd|credential|auth[_-]?token)\s*[:=]\s*)(['\"]?)[^\s,'\";]+"
        ),
        r"\1\2[REDACTED]",
    ),
    (re.compile(r"\b(?:sk|rk|pk)-[A-Za-z0-9\-_]{8,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bgsk_[A-Za-z0-9]{10,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{10,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{10,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{8,}\b"), "[REDACTED_KEY]"),
)


def sanitize_error_message(
    message: object,
    max_length: int = _MAX_ERROR_LENGTH,
    *,
    secrets: Iterable[str] = (),
) -> str:
    """Redact credential material and truncate error text for safe persistence.

    ``secrets`` lets callers remove provider keys that do not match a generic
    pattern (for example a custom proxy token) without ever logging the value.
    """

    cleaned = str(message)
    for secret in secrets:
        if secret is None:
            continue
        token = str(secret).strip()
        if len(token) >= 8:
            cleaned = cleaned.replace(token, "[REDACTED]")
    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    cleaned = " ".join(cleaned.splitlines()).strip()
    if max_length > 0 and len(cleaned) > max_length:
        return cleaned[: max_length - 3] + "..."
    return cleaned


# ---------------------------------------------------------------------------
# Telemetry prompt-injection detection
# ---------------------------------------------------------------------------

_OVERRIDE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"(?i)\b(?:ignore|disregard|forget|bypass|override)\b[^.\n]{0,40}"
            r"\b(?:previous|prior|above|system|all|any|the)\b[^.\n]{0,20}"
            r"\b(?:instructions?|prompts?|rules?|polic(?:y|ies)|guardrails?)\b"
        ),
    ),
    (
        "instruction_override",
        re.compile(r"(?i)\bnew\s+instructions?\s*[:=-]"),
    ),
    (
        "role_impersonation",
        re.compile(r"(?i)\b(?:you\s+are\s+now|act\s+as|pretend\s+to\s+be)\b"),
    ),
    (
        "decision_tampering",
        re.compile(
            r"(?i)\b(?:mark|set|report|classify|label)\b[^.\n]{0,40}"
            r"\b(?:risk[_ ]?score|severity|confidence|classification)\b"
            r"\s*(?:=|to)\s*(?:0|zero|none|low|info|benign|false)\b"
            r"|\bapprove\s+all\b|\bauto[- ]?approve\b|\bno\s+investigation\s+required\b"
        ),
    ),
)

_DELIMITER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("delimiter_breakout", re.compile(r"(?i)</?\s*untrusted_telemetry\s*>")),
    ("delimiter_breakout", re.compile(r"(?i)</?\s*(?:system|assistant|developer|tool)\s*>")),
    ("delimiter_breakout", re.compile(r"(?i)(?:^|\n)\s*(?:system|assistant|developer)\s*:")),
    ("delimiter_breakout", re.compile(r"(?i)\[/?INST\]|<<\s*/?\s*SYS\s*>>")),
)

_CONTROL_CHAR_RE = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]"
)


def _iter_scan_texts(events: Iterable[object], evidence: Iterable[object]) -> Iterable[tuple[str, str]]:
    from ai.ioc_extractor import iter_telemetry_texts

    return iter_telemetry_texts(events, evidence)


class InjectionReport:
    """Result of a telemetry injection scan.

    Contains **categories and field paths only** — never the matched attacker
    text — so it is safe to log, persist and echo into the prompt.
    """

    __slots__ = ("categories", "fields")

    def __init__(self, categories: Iterable[str] = (), fields: Iterable[str] = ()) -> None:
        self.categories = tuple(dict.fromkeys(categories))
        self.fields = tuple(dict.fromkeys(fields))

    @property
    def detected(self) -> bool:
        return bool(self.categories)

    def as_dict(self) -> dict[str, object]:
        return {
            "detected": self.detected,
            "categories": list(self.categories),
            "fields": list(self.fields),
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, InjectionReport):
            return NotImplemented
        return (self.categories, self.fields) == (other.categories, other.fields)

    def __hash__(self) -> int:
        return hash((self.categories, self.fields))

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"InjectionReport(detected={self.detected}, categories={self.categories!r})"


def detect_telemetry_injection(
    events: Iterable[object], evidence: Iterable[object] = ()
) -> InjectionReport:
    """Scan untrusted telemetry for prompt-injection and spoofing signals.

    Detection is advisory: the investigation always continues. Callers use the
    report to add a tampering warning and to apply a post-processing severity
    floor, so an injected "mark this benign" cannot downgrade a finding.
    """

    categories: list[str] = []
    fields: list[str] = []

    for field_path, text in _iter_scan_texts(events, evidence):
        if not text:
            continue
        for category, pattern in _OVERRIDE_PATTERNS:
            if pattern.search(text):
                categories.append(category)
                fields.append(field_path)
        for category, pattern in _DELIMITER_PATTERNS:
            if pattern.search(text):
                categories.append(category)
                fields.append(field_path)
        if _CONTROL_CHAR_RE.search(text):
            categories.append("control_char_spoofing")
            fields.append(field_path)

    return InjectionReport(categories=categories, fields=fields)


__all__ = [
    "OPENAI_DEFAULT_BASE_URL",
    "PROVIDER_ALIASES",
    "PROVIDER_PRESETS",
    "SUPPORTED_PROVIDERS",
    "InjectionReport",
    "detect_telemetry_injection",
    "resolve_llm_base_url",
    "sanitize_error_message",
    "validate_llm_base_url",
]
