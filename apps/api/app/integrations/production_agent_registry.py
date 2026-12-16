"""Connect the team agents to the FastAPI investigation runtime.

The transport is deliberately OpenAI Chat Completions compatible, so the same
code works against OpenRouter, Groq, Google Gemini's OpenAI-compatible endpoint,
GitHub Models and any other compatible gateway. Free-tier providers are often
rate limited: ``OpenAILogAnalystModel`` adds bounded jittered retries for HTTP
429/502/503/504, honours ``Retry-After`` within the request deadline, and can
fail over to ``LLM_FALLBACK_MODEL`` when configured.
"""
from __future__ import annotations

import random
import time
from collections.abc import Mapping
from copy import copy
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

import httpx

from ai.agents import LogAnalystAgent
from ai.agents import build_registry as build_team_registry
from ai.agents.llm_backed import build_llm_investigation_registry, llm_configured
from ai.alert_compressor import DEFAULT_BURST_THRESHOLD
from ai.interfaces import AgentRegistry
from ai.llm_security import (
    OPENAI_DEFAULT_BASE_URL,
    resolve_llm_base_url,
    validate_llm_base_url,
)
from ai.mas.client import AnthropicClient, FailoverClient, JarvisAIClient, NvidiaNimClient
from ai.schemas.outputs import AgentInput, LogAnalystOutput
from ai.triage_cache import TriageResponseCache
from app.core.config import Settings, get_settings
from app.integrations.soc_references import (
    render_reference_context,
    retrieve_soc_references,
)

OPENAI_HOST = "api.openai.com"
RETRYABLE_STATUS_CODES = frozenset({429, 502, 503, 504})
MAX_RETRIES_LIMIT = 5
MAX_HEADER_VALUE_LENGTH = 512

# Indirection keeps retry timing fully mockable in tests (no real sleeps).
def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _monotonic() -> float:
    return time.monotonic()


def _uniform(low: float, high: float) -> float:
    return random.uniform(low, high)


def _safe_header_value(name: str, value: object) -> str:
    text = str(value or "").strip()
    if len(text) > MAX_HEADER_VALUE_LENGTH or any(char in text for char in "\r\n\0"):
        raise ValueError(f"{name} contains an invalid header value")
    return text


def _provider_headers(settings: Settings) -> dict[str, str]:
    """Optional OpenRouter attribution headers (sent only to OpenRouter)."""

    headers: dict[str, str] = {}
    referer = _safe_header_value("LLM_HTTP_REFERER", settings.llm_http_referer)
    title = _safe_header_value("LLM_X_TITLE", settings.llm_x_title)
    if referer:
        headers["HTTP-Referer"] = referer
    if title:
        headers["X-Title"] = title
    return headers


def _validated_chat_url(base_url: str) -> tuple[str, bool]:
    """Return (chat completions URL, is_openai). Never echoes the URL in errors."""

    normalized = validate_llm_base_url(base_url)
    parts = urlsplit(normalized)
    path = parts.path.rstrip("/")
    if path.endswith("/chat/completions"):
        chat_url = normalized.rstrip("/")
    else:
        chat_url = normalized.rstrip("/") + "/chat/completions"
    is_openai = (parts.hostname or "").rstrip(".").casefold() == OPENAI_HOST
    return chat_url, is_openai


def _retry_after_seconds(response: httpx.Response) -> float | None:
    """Parse ``Retry-After`` as delta-seconds or an HTTP date."""

    raw = response.headers.get("Retry-After")
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - datetime.now(UTC)).total_seconds())


def _extract_content(response: httpx.Response) -> str:
    """Extract assistant text without exposing the provider body in errors."""

    try:
        payload = response.json()
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError):
        raise RuntimeError("Log Analyst provider did not return a usable response") from None
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Log Analyst provider returned no text") from None
    return content


class OpenAILogAnalystModel:
    """Chat Completions client for OpenAI and OpenAI-compatible free-tier providers.

    OpenAI:     LLM_BASE_URL=https://api.openai.com/v1
    OpenRouter: LLM_BASE_URL=https://openrouter.ai/api/v1
    Groq:       LLM_BASE_URL=https://api.groq.com/openai/v1
    Gemini:     LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
    GitHub:     LLM_BASE_URL=https://models.inference.ai.azure.com

    Retry sleeps use ``time.sleep`` via a module-level indirection so unit tests
    can make the suite deterministic and instantaneous.
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float,
        base_url: str = OPENAI_DEFAULT_BASE_URL,
        *,
        fallback_model: str | None = None,
        max_retries: int = 0,
        backoff_seconds: float = 0.5,
        max_backoff_seconds: float = 8.0,
        extra_headers: Mapping[str, str] | None = None,
    ) -> None:
        self._api_key = str(api_key or "").strip()
        if not self._api_key:
            raise ValueError("LLM_API_KEY must be configured")
        self._model = str(model or "").strip()
        if not self._model:
            raise ValueError("LLM_MODEL must be configured")
        self._timeout = float(timeout)
        if self._timeout <= 0:
            raise ValueError("LLM_TIMEOUT_SECONDS must be greater than zero")
        self._fallback_model = str(fallback_model or "").strip() or None
        if self._fallback_model == self._model:
            self._fallback_model = None
        self._max_retries = min(max(0, int(max_retries)), MAX_RETRIES_LIMIT)
        self._backoff_seconds = max(0.0, float(backoff_seconds))
        self._max_backoff_seconds = max(0.0, float(max_backoff_seconds))
        self._url, self._is_openai = _validated_chat_url(base_url)
        self._extra_headers = {
            _safe_header_value("extra header name", name): _safe_header_value(name, value)
            for name, value in (extra_headers or {}).items()
            if str(name).strip()
        }

    # -- retry helpers ----------------------------------------------------

    def _backoff_delay(self, attempt: int) -> float:
        """Bounded exponential backoff with up to 25% jitter."""

        if self._backoff_seconds <= 0 or self._max_backoff_seconds <= 0:
            return 0.0
        exponential = self._backoff_seconds * (2 ** attempt)
        capped = min(exponential, self._max_backoff_seconds)
        jitter = _uniform(0.0, capped * 0.25) if capped > 0 else 0.0
        return min(capped + jitter, self._max_backoff_seconds)

    @staticmethod
    def _request_timeout(default_timeout: float, deadline: float, first_attempt: bool) -> float:
        if first_attempt:
            return default_timeout
        remaining = deadline - _monotonic()
        return max(0.05, min(default_timeout, remaining))

    @staticmethod
    def _wait_within_deadline(delay: float, deadline: float) -> bool:
        if delay <= 0:
            return _monotonic() < deadline
        if delay > deadline - _monotonic():
            return False
        _sleep(delay)
        return _monotonic() < deadline

    # -- invocation -------------------------------------------------------

    def invoke(self, prompt: str, response_format: dict | None = {"type": "json_object"}) -> str:
        body_base: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
        }
        if response_format:
            body_base["response_format"] = response_format
        if self._is_openai:
            body_base["store"] = False  # OpenAI-only parameter; other providers may reject it

        headers = {**self._extra_headers, "Authorization": f"Bearer {self._api_key}"}
        models = [self._model]
        if self._fallback_model:
            models.append(self._fallback_model)

        deadline = _monotonic() + self._timeout
        last_status: int | None = None
        last_transport_error = False

        for model_index, model in enumerate(models):
            body = {**body_base, "model": model}
            for attempt in range(self._max_retries + 1):
                if _monotonic() >= deadline:
                    break
                first_attempt = model_index == 0 and attempt == 0
                try:
                    response = httpx.post(
                        self._url,
                        headers=headers,
                        json=body,
                        timeout=self._request_timeout(self._timeout, deadline, first_attempt),
                        follow_redirects=False,
                    )
                except httpx.RequestError:
                    last_transport_error = True
                    last_status = None
                    if attempt < self._max_retries and self._wait_within_deadline(
                        self._backoff_delay(attempt), deadline
                    ):
                        continue
                    break

                status = response.status_code
                if 200 <= status < 300:
                    return _extract_content(response)

                last_status = status
                last_transport_error = False
                if status in RETRYABLE_STATUS_CODES and attempt < self._max_retries:
                    delay = _retry_after_seconds(response)
                    if delay is None:
                        delay = self._backoff_delay(attempt)
                    if self._wait_within_deadline(delay, deadline):
                        continue
                break

            # Only a transient/rate-limit failure justifies trying the fallback model.
            if not (last_transport_error or last_status in RETRYABLE_STATUS_CODES):
                break

        if last_status is not None:
            raise RuntimeError(f"Log Analyst provider returned HTTP {last_status}") from None
        raise RuntimeError("Log Analyst provider did not return a usable response") from None


class GroundedLogAnalyst(LogAnalystAgent):
    """Log Analyst that appends reviewed SOC references to its per-request prompt.

    The shared instance owns the optional :class:`TriageResponseCache` and the
    burst-compression threshold. ``copy.copy(self)`` keeps per-request prompt
    grounding isolated while the *same* thread-safe cache object is inherited by
    every shallow copy, so a cache hit is shared across distinct investigations.
    """

    def __init__(
        self,
        llm: Any | None = None,
        *,
        max_retries: int | None = None,
        cache: TriageResponseCache | None = None,
        burst_threshold: int = DEFAULT_BURST_THRESHOLD,
    ) -> None:
        super().__init__(
            llm,
            max_retries=max_retries,
            cache=cache,
            burst_threshold=burst_threshold,
        )

    def analyze(self, agent_input: AgentInput) -> LogAnalystOutput:
        from app.integrations.event_grouping import merge_outputs, split_batches

        # Small inputs keep the original single-call path (cache + burst compression).
        batches = (
            split_batches(agent_input, size=4)
            if len(agent_input.events) > 20
            else [agent_input]
        )
        outputs: list[LogAnalystOutput] = []
        for batch in batches:
            # References are selected per batch: each request stays small but grounded.
            references = retrieve_soc_references(event.event_category for event in batch.events)
            # Keep the shared agent's prompt unchanged across concurrent investigations.
            analyst = copy(self)
            analyst.system_prompt += "\n\n" + render_reference_context(references)
            outputs.append(LogAnalystAgent.analyze(analyst, batch))
            # Observability only: last completed run wins. Prompt and cache stay isolated.
            self.last_run_metrics = analyst.last_run_metrics

        return outputs[0] if len(outputs) == 1 else merge_outputs(outputs)

    def triage_cache_stats(self) -> dict[str, Any]:
        """Return secret-free cache counters for health/diagnostic endpoints."""

        cache = self.cache
        if cache is None:
            return {"enabled": False}
        return {
            "enabled": True,
            "ttl_seconds": cache.ttl_seconds,
            "max_entries": cache.max_entries,
            "size": len(cache),
            **cache.stats.as_dict(),
        }


@lru_cache(maxsize=8)
def _shared_triage_cache(ttl_seconds: int, max_entries: int) -> TriageResponseCache:
    """Process-wide cache shared across registry rebuilds.

    The production factory is invoked once per investigation, so a cache created
    inside each ``build_registry()`` call would never produce a cross-request hit.
    Keying the singleton by the validated bounds keeps the cache shared while
    still honouring configuration changes (a new TTL/size yields a new cache).
    """

    return TriageResponseCache(ttl_seconds=ttl_seconds, max_entries=max_entries)


def build_triage_cache(settings: Settings) -> TriageResponseCache | None:
    """Build (or reuse) the shared cache described by settings; ``None`` disables it."""

    if not settings.log_analyst_cache_enabled:
        return None
    return _shared_triage_cache(
        settings.log_analyst_cache_ttl_seconds,
        settings.log_analyst_cache_max_entries,
    )


def clear_shared_triage_cache() -> None:
    """Drop process-wide cache references (useful after configuration changes)."""

    _shared_triage_cache.cache_clear()


def _api_key(settings: Settings) -> str:
    value = settings.llm_api_key
    if value is None:
        return ""
    if hasattr(value, "get_secret_value"):
        return value.get_secret_value().strip()
    return str(value).strip()


def build_llm_client(settings: Settings) -> OpenAILogAnalystModel:
    """Build the shared OpenAI-compatible client from validated settings."""

    key = _api_key(settings)
    if not key or key.startswith("replace-with-"):
        raise RuntimeError("LLM is not configured on this deployment")
    base_url = resolve_llm_base_url(settings.llm_provider, settings.llm_base_url)
    is_openrouter = (urlsplit(base_url).hostname or "").rstrip(".").casefold() == "openrouter.ai"
    return OpenAILogAnalystModel(
        api_key=key,
        model=settings.llm_model,
        timeout=settings.llm_timeout_seconds,
        base_url=base_url,
        fallback_model=settings.llm_fallback_model or None,
        max_retries=settings.llm_max_retries,
        backoff_seconds=settings.llm_retry_backoff_seconds,
        max_backoff_seconds=settings.llm_retry_max_backoff_seconds,
        extra_headers=_provider_headers(settings) if is_openrouter else None,
    )


def build_registry(*, settings: Settings | None = None) -> AgentRegistry:
    """Build the production registry from validated settings.

    A missing/placeholder LLM key keeps the deterministic fallback. With a real
    key, the real Log Analyst is wired with the shared triage cache (when
    enabled) and the configured alert-burst compression threshold.
    """

    resolved = settings if settings is not None else get_settings()
    key = _api_key(resolved)
    registry = build_team_registry()

    # When the selected provider is configured, upgrade all five investigation
    # agents to its compatible client. Each agent keeps its own schema and role.
    if llm_configured(resolved):
        provider = (getattr(resolved, "llm_provider", "") or "").strip().casefold()
        llm_base_url = (getattr(resolved, "llm_base_url", "") or "").casefold()
        use_nvidia = provider == "nvidia" or (
            provider != "anthropic" and "integrate.api.nvidia.com" in llm_base_url
        )
        nvidia_key = getattr(resolved, "nvidia_api_key", None)
        nvidia_value = (
            nvidia_key.get_secret_value().strip()
            if hasattr(nvidia_key, "get_secret_value")
            else str(nvidia_key or "").strip()
        )
        if use_nvidia:
            jarvis_key = getattr(resolved, "jarvisai_api_key", None)
            jarvis_value = (
                jarvis_key.get_secret_value().strip()
                if hasattr(jarvis_key, "get_secret_value")
                else str(jarvis_key or "").strip()
            )
            jarvis_client = (
                JarvisAIClient(
                    api_key=jarvis_value,
                    base_url=resolved.jarvisai_base_url,
                    fallback_models=[
                        str(getattr(resolved, "jarvisai_fallback_model", "") or "").strip()
                    ],
                    timeout_seconds=resolved.llm_timeout_seconds,
                    max_retries=resolved.llm_max_retries,
                    backoff_seconds=resolved.llm_retry_backoff_seconds,
                    max_backoff_seconds=resolved.llm_retry_max_backoff_seconds,
                )
                if jarvis_value
                else None
            )
            if nvidia_value:
                primary_client = NvidiaNimClient(
                    api_key=nvidia_value,
                    base_url=resolved.llm_base_url,
                    timeout_seconds=resolved.llm_timeout_seconds,
                    max_retries=resolved.llm_max_retries,
                    backoff_seconds=resolved.llm_retry_backoff_seconds,
                    max_backoff_seconds=resolved.llm_retry_max_backoff_seconds,
                )
                client = (
                    FailoverClient(
                        primary_client,
                        backup=jarvis_client,
                        backup_model=resolved.jarvisai_model,
                    )
                    if jarvis_client
                    else primary_client
                )
                model = resolved.llm_model
            elif jarvis_client:
                client = FailoverClient(
                    jarvis_client, backup_model=resolved.jarvisai_model
                )
                model = resolved.jarvisai_model
            else:
                raise RuntimeError("Neither NVIDIA nor JarvisAI is configured")
        else:
            api_key = resolved.anthropic_api_key
            anthropic_value = (
                api_key.get_secret_value().strip()
                if hasattr(api_key, "get_secret_value")
                else str(api_key or "").strip()
            )
            if not anthropic_value:
                raise RuntimeError("ANTHROPIC_API_KEY is not configured")
            client = AnthropicClient(
                api_key=anthropic_value,
                base_url=resolved.anthropic_base_url,
                version=resolved.anthropic_version,
                timeout_seconds=resolved.anthropic_timeout_seconds,
                max_retries=resolved.anthropic_max_retries,
                backoff_seconds=resolved.anthropic_retry_backoff_seconds,
            )
            model = resolved.anthropic_model
        llm_registry = build_llm_investigation_registry(
            client=client,
            model=model,
            max_tokens=resolved.anthropic_max_tokens,
        )
        for name in ("log_analyst", "correlation_agent", "threat_hunter", "incident_analyst", "response_advisor"):
            registry.register(name, llm_registry.get(name))
        return registry

    if not key or key.startswith("replace-with-"):
        return registry
    registry.register(
        "log_analyst",
        # Transport retries live in the client; node-level retries cover the
        # whole agent stage. Keeping this at 0 avoids multiplicative retries.
        GroundedLogAnalyst(
            llm=build_llm_client(resolved),
            max_retries=0,
            cache=build_triage_cache(resolved),
            burst_threshold=resolved.log_analyst_burst_threshold,
        ),
    )
    return registry


# Backwards-compatible descriptive alias for the registry factory.
build_production_agent_registry = build_registry


__all__ = [
    "OPENAI_HOST",
    "RETRYABLE_STATUS_CODES",
    "GroundedLogAnalyst",
    "OpenAILogAnalystModel",
    "build_llm_client",
    "build_production_agent_registry",
    "build_registry",
    "build_triage_cache",
    "clear_shared_triage_cache",
]
