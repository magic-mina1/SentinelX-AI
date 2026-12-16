"""Per-run telemetry for the Log Analyst agent.

One ``AgentRunMetrics`` record is attached to every successful (and, where it
makes sense, failed) analysis as ``LogAnalystAgent.last_run_metrics``. It is
intentionally small and secret-free: counts, timings, booleans and a sanitized
model name. It never carries raw telemetry, prompts or provider credentials.

Logging goes through :func:`ai.llm_security.sanitize_error_message` so an
unexpected exception while formatting cannot leak a key.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from ai.llm_security import sanitize_error_message

__all__ = ["CACHE_STATUSES", "AgentRunMetrics", "detect_model_name", "log_run_metrics"]

LOGGER = logging.getLogger("sentinelx.ai.log_analyst")

CACHE_STATUSES = ("hit", "miss", "disabled")
CacheStatus = Literal["hit", "miss", "disabled"]

_MAX_MODEL_NAME_CHARS = 120


def detect_model_name(llm: Any) -> str:
    """Best-effort, sanitized model identifier for telemetry."""

    if llm is None:
        return "none"
    for attribute in ("model_name", "model", "_model_name", "model_id"):
        value = getattr(llm, attribute, None)
        if isinstance(value, str) and value.strip():
            return sanitize_error_message(value.strip(), _MAX_MODEL_NAME_CHARS)
    return type(llm).__name__


@dataclass
class AgentRunMetrics:
    incident_id: str = ""
    latency_ms: int = 0
    cache_status: CacheStatus = "disabled"
    input_event_count: int = 0
    compressed_event_count: int = 0
    ioc_count: int = 0
    sigma_hit_count: int = 0
    injection_detected: bool = False
    retry_count: int = 0
    model_name: str = "none"
    prompt_version: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.cache_status not in CACHE_STATUSES:
            raise ValueError(f"cache_status must be one of {CACHE_STATUSES}")
        for name in (
            "latency_ms",
            "input_event_count",
            "compressed_event_count",
            "ioc_count",
            "sigma_hit_count",
            "retry_count",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be >= 0")

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("extra", None)
        return payload

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), sort_keys=True, separators=(",", ":"))


def log_run_metrics(metrics: AgentRunMetrics, *, logger: logging.Logger | None = None) -> None:
    """Emit one sanitized, single-line structured log record."""

    target = logger or LOGGER
    try:
        line = metrics.to_json()
    except Exception as exc:  # pragma: no cover - defensive only
        line = json.dumps({"error": sanitize_error_message(str(exc))})
    target.info("log_analyst.run %s", sanitize_error_message(line, 1200))
