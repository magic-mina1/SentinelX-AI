"""Anthropic Messages API client with URL normalization, retries, and typed errors."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from ai.llm_security import sanitize_error_message

DEFAULT_ANTHROPIC_BASE_URL = "https://api.anthropic.com"
DEFAULT_ANTHROPIC_VERSION = "2023-06-01"
RETRYABLE_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504, 529})

DEFAULT_NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_JARVISAI_BASE_URL = "https://jarvisai.to/v1"


class AnthropicError(Exception):
    """Base class for all typed Anthropic client failures."""


class AnthropicConfigError(AnthropicError):
    """Invalid client configuration or missing credentials."""


class AnthropicTransportError(AnthropicError):
    """Network/transport failure after retries."""


class AnthropicHTTPError(AnthropicError):
    """Provider returned a non-2xx HTTP response."""

    def __init__(self, status_code: int, message: str, *, retryable: bool = False) -> None:
        self.status_code = status_code
        self.message = message
        self.retryable = retryable
        super().__init__(f"Anthropic HTTP {status_code}: {message}")


class AnthropicResponseError(AnthropicError):
    """Provider returned malformed JSON or an unexpected payload shape."""


@dataclass
class AnthropicMessage:
    text: str
    model: str
    stop_reason: str | None
    message_id: str | None = None
    usage: dict[str, int] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


def normalize_anthropic_base_url(base_url: str | None) -> str:
    """Normalize the base URL so both ``.../v1`` and host-only forms work.

    The client appends ``/v1/messages`` and ``/v1/models`` itself, so a trailing
    ``/v1`` (or full endpoint path) on the configured base URL must be stripped
    exactly once to prevent ``/v1/v1`` URLs.
    """
    raw = (base_url or DEFAULT_ANTHROPIC_BASE_URL).strip()
    if not raw:
        raw = DEFAULT_ANTHROPIC_BASE_URL
    try:
        parts = urlsplit(raw)
        _ = parts.port
    except ValueError as exc:
        raise AnthropicConfigError("ANTHROPIC_BASE_URL is not a valid URL") from exc
    if parts.scheme.casefold() != "https":
        raise AnthropicConfigError("ANTHROPIC_BASE_URL must use https://")
    if not parts.hostname or parts.username or parts.password:
        raise AnthropicConfigError("ANTHROPIC_BASE_URL must not embed credentials")
    if parts.query or parts.fragment:
        raise AnthropicConfigError("ANTHROPIC_BASE_URL must not include query or fragment")
    path = parts.path.rstrip("/")
    for suffix in ("/v1/messages", "/v1/models", "/v1"):
        if path.casefold().endswith(suffix):
            path = path[: -len(suffix)].rstrip("/")
            break
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _build_url(base_url: str, endpoint: str) -> str:
    return f"{normalize_anthropic_base_url(base_url)}/v1/{endpoint.lstrip('/')}"


def _strip_think_blocks(text: str) -> str:
    """Remove <think>...</think> reasoning blocks (including unclosed prefixes).

    Handles both closed blocks and truncated/unclosed <think> prefixes that
    may appear when reasoning tokens are cut off.
    """
    if not isinstance(text, str):
        return text
    # Remove closed <think>...</think> blocks (greedy across newlines).
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    # Remove any remaining unclosed <think> prefix (truncated reasoning).
    text = re.sub(r"<think>.*", "", text, flags=re.DOTALL | re.IGNORECASE)
    return text.strip()


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract and repair one JSON object from an LLM text response.

    Handles <think> reasoning blocks, markdown fences, prose around the object,
    and trailing commas. Never evaluates code; only ``json.loads`` on bounded
    candidate substrings.
    """
    if not isinstance(text, str) or not text.strip():
        raise AnthropicResponseError("Model response was empty")
    # Strip reasoning blocks first so they don't pollute JSON extraction.
    text = _strip_think_blocks(text)
    if not text.strip():
        raise AnthropicResponseError("Model response was empty after stripping reasoning")
    cleaned = text.replace("\ufeff", "").replace("\u200b", "").strip()

    candidates: list[str] = []
    # 1. Candidate objects starting at each top-level-ish opening brace using a
    # string-aware balanced-brace scan.
    for start, char in enumerate(cleaned):
        if char != "{":
            continue
        depth = 0
        in_string = False
        escaped = False
        for index in range(start, len(cleaned)):
            ch = cleaned[index]
            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(cleaned[start : index + 1])
                    break
        if candidates:
            break
    if not candidates and "{" in cleaned and "}" in cleaned:
        candidates.append(cleaned[cleaned.find("{") : cleaned.rfind("}") + 1])
    # Also try the full fenced payload in case prose contains stray braces.
    fenced = re.findall(r"```(?:json)?\s*(.*?)```", cleaned, flags=re.IGNORECASE | re.DOTALL)
    candidates.extend(block.strip() for block in fenced if block.strip())

    for candidate in candidates:
        if not candidate:
            continue
        try:
            value = json.loads(candidate)
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass
        repaired = re.sub(r",\s*([}\]])", r"\1", candidate)
        repaired = repaired.replace("\u201c", '"').replace("\u201d", '"')
        try:
            value = json.loads(repaired)
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            continue
    raise AnthropicResponseError("Model response did not contain a valid JSON object")


def _extract_text(data: dict[str, Any]) -> str:
    content = data.get("content")
    if not isinstance(content, list):
        raise AnthropicResponseError("Anthropic response missing content list")
    parts: list[str] = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
            parts.append(block["text"])
    if not parts:
        raise AnthropicResponseError("Anthropic response contained no text blocks")
    return "\n".join(parts)


class AnthropicClient:
    """Minimal async Anthropic Messages API client (no SDK dependency)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_ANTHROPIC_BASE_URL,
        version: str = DEFAULT_ANTHROPIC_VERSION,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        backoff_seconds: float = 0.5,
        max_backoff_seconds: float = 8.0,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self.base_url = normalize_anthropic_base_url(base_url)
        self.version = (version or DEFAULT_ANTHROPIC_VERSION).strip()
        self.timeout_seconds = max(0.1, float(timeout_seconds))
        self.max_retries = max(0, int(max_retries))
        self.backoff_seconds = max(0.0, float(backoff_seconds))
        self.max_backoff_seconds = max(self.backoff_seconds, float(max_backoff_seconds))
        self.transport = transport
        self._sleep = sleep

    @property
    def messages_url(self) -> str:
        return _build_url(self.base_url, "messages")

    @property
    def models_url(self) -> str:
        return _build_url(self.base_url, "models")

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    def _headers(self) -> dict[str, str]:
        if not self._api_key:
            raise AnthropicConfigError("ANTHROPIC_API_KEY is not configured")
        return {
            "x-api-key": self._api_key,
            "anthropic-version": self.version,
            "content-type": "application/json",
        }

    def _redact(self, message: object) -> str:
        return sanitize_error_message(message, max_length=500, secrets=(self._api_key,))

    async def _request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        headers = self._headers()
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout_seconds, transport=self.transport
                ) as client:
                    response = await client.request(
                        method, url, headers=headers, json=json_body, params=params
                    )
            except httpx.HTTPError as exc:
                last_error = AnthropicTransportError(
                    self._redact(f"Anthropic request failed: {type(exc).__name__}")
                )
                if attempt < self.max_retries:
                    await self._backoff(attempt)
                    continue
                raise last_error from None

            if response.status_code >= 400:
                retryable = response.status_code in RETRYABLE_STATUS
                message = self._extract_error_message(response)
                last_error = AnthropicHTTPError(
                    response.status_code, message, retryable=retryable
                )
                if retryable and attempt < self.max_retries:
                    delay = self._retry_after(response, attempt)
                    await self._sleep(delay)
                    continue
                raise last_error
            try:
                data = response.json()
            except ValueError as exc:
                raise AnthropicResponseError("Anthropic response was not valid JSON") from exc
            if not isinstance(data, dict):
                raise AnthropicResponseError("Anthropic response was not a JSON object")
            return data
        raise last_error or AnthropicTransportError("Anthropic request failed")

    def _extract_error_message(self, response: httpx.Response) -> str:
        try:
            payload = response.json()
        except ValueError:
            payload = None
        message = ""
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                message = str(error.get("message") or error.get("type") or "")
            elif isinstance(error, str):
                message = error
            if not message:
                message = str(payload.get("message") or "")
        if not message:
            message = response.text[:300] if response.text else response.reason_phrase or "request failed"
        return self._redact(message)

    async def _backoff(self, attempt: int) -> None:
        delay = min(self.max_backoff_seconds, self.backoff_seconds * (2**attempt))
        await self._sleep(delay)

    def _retry_after(self, response: httpx.Response, attempt: int) -> float:
        header = response.headers.get("retry-after")
        if header:
            try:
                return min(self.max_backoff_seconds, max(0.0, float(header)))
            except ValueError:
                pass
        return min(self.max_backoff_seconds, self.backoff_seconds * (2**attempt))

    async def create_message(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
        metadata: dict[str, Any] | None = None,
    ) -> AnthropicMessage:
        """Call ``POST {base}/v1/messages`` and return extracted text + usage."""
        if not model or not model.strip():
            raise AnthropicConfigError("Anthropic model must not be empty")
        body: dict[str, Any] = {
            "model": model.strip(),
            "max_tokens": int(max_tokens),
            "temperature": float(temperature),
            "system": system,
            "messages": messages,
        }
        if metadata:
            body["metadata"] = metadata
        data = await self._request("POST", self.messages_url, json_body=body)
        text = _extract_text(data)
        raw_usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        usage: dict[str, int] = {}
        for key in ("input_tokens", "output_tokens"):
            try:
                usage[key] = int(raw_usage.get(key, 0) or 0)
            except (TypeError, ValueError):
                usage[key] = 0
        return AnthropicMessage(
            text=text,
            model=str(data.get("model") or model),
            stop_reason=data.get("stop_reason"),
            message_id=str(data.get("id")) if data.get("id") else None,
            usage=usage,
            raw=data,
        )

    async def list_models(self, *, limit: int = 100) -> list[dict[str, Any]]:
        """Call ``GET {base}/v1/models`` and return model metadata entries."""
        data = await self._request("GET", self.models_url, params={"limit": int(limit)})
        items = data.get("data")
        if not isinstance(items, list):
            raise AnthropicResponseError("Anthropic models response missing data list")
        return [item for item in items if isinstance(item, dict)]


# ---------------------------------------------------------------------------
# OpenAI-compatible Nvidia NIM client
# ---------------------------------------------------------------------------


class NvidiaNimClient:
    """Async OpenAI-compatible client for NVIDIA NIM (https://integrate.api.nvidia.com/v1).

    Uses ``POST {base_url}/chat/completions`` with ``Authorization: Bearer <api_key>``.
    Returns the same ``AnthropicMessage`` interface so it is a drop-in replacement
    for ``AnthropicClient`` in the MAS pipeline and investigation agents.
    """

    provider_name = "nvidia"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_NVIDIA_BASE_URL,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        backoff_seconds: float = 0.5,
        max_backoff_seconds: float = 8.0,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self.base_url = (base_url or DEFAULT_NVIDIA_BASE_URL).strip().rstrip("/")
        self.timeout_seconds = max(0.1, float(timeout_seconds))
        self.max_retries = max(0, int(max_retries))
        self.backoff_seconds = max(0.0, float(backoff_seconds))
        self.max_backoff_seconds = max(self.backoff_seconds, float(max_backoff_seconds))
        self.transport = transport
        self._sleep = sleep

    @property
    def messages_url(self) -> str:
        return f"{self.base_url}/chat/completions"

    @property
    def models_url(self) -> str:
        return f"{self.base_url}/models"

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    def _headers(self) -> dict[str, str]:
        if not self._api_key:
            raise AnthropicConfigError("NVIDIA_API_KEY is not configured")
        return {
            "Authorization": f"Bearer {self._api_key}",
            "content-type": "application/json",
        }

    def _redact(self, message: object) -> str:
        return sanitize_error_message(message, max_length=500, secrets=(self._api_key,))

    async def _request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        headers = self._headers()
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout_seconds, transport=self.transport
                ) as client:
                    response = await client.request(
                        method, url, headers=headers, json=json_body, params=params
                    )
            except httpx.HTTPError as exc:
                last_error = AnthropicTransportError(
                    self._redact(f"NVIDIA request failed: {type(exc).__name__}")
                )
                if attempt < self.max_retries:
                    await self._backoff(attempt)
                    continue
                raise last_error from None

            if response.status_code >= 400:
                retryable = response.status_code in RETRYABLE_STATUS
                message = self._extract_error_message(response)
                last_error = AnthropicHTTPError(
                    response.status_code, message, retryable=retryable
                )
                if retryable and attempt < self.max_retries:
                    delay = self._retry_after(response, attempt)
                    await self._sleep(delay)
                    continue
                raise last_error
            try:
                data = response.json()
            except ValueError as exc:
                raise AnthropicResponseError("NVIDIA response was not valid JSON") from exc
            if not isinstance(data, dict):
                raise AnthropicResponseError("NVIDIA response was not a JSON object")
            return data
        raise last_error or AnthropicTransportError("NVIDIA request failed")

    def _extract_error_message(self, response: httpx.Response) -> str:
        try:
            payload = response.json()
        except ValueError:
            payload = None
        message = ""
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                message = str(error.get("message") or error.get("type") or "")
            elif isinstance(error, str):
                message = error
            if not message:
                message = str(payload.get("message") or "")
        if not message:
            message = response.text[:300] if response.text else response.reason_phrase or "request failed"
        return self._redact(message)

    async def _backoff(self, attempt: int) -> None:
        delay = min(self.max_backoff_seconds, self.backoff_seconds * (2**attempt))
        await self._sleep(delay)

    def _retry_after(self, response: httpx.Response, attempt: int) -> float:
        header = response.headers.get("retry-after")
        if header:
            try:
                return min(self.max_backoff_seconds, max(0.0, float(header)))
            except ValueError:
                pass
        return min(self.max_backoff_seconds, self.backoff_seconds * (2**attempt))

    async def create_message(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 4096,
        temperature: float = 0.0,
        metadata: dict[str, Any] | None = None,
    ) -> AnthropicMessage:
        """Call ``POST {base}/chat/completions`` and return extracted text + usage."""
        if not model or not model.strip():
            raise AnthropicConfigError("NVIDIA model must not be empty")
        # Build OpenAI-compatible messages with system prompt
        oai_messages: list[dict[str, str]] = []
        if system:
            oai_messages.append({"role": "system", "content": system})
        for msg in messages:
            oai_messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})

        # Ensure max_tokens is large enough to avoid truncating thinking tokens.
        # NVIDIA NIM models need at least 4096 to reliably emit the full JSON.
        effective_max_tokens = max(int(max_tokens or 0), 4096)

        body: dict[str, Any] = {
            "model": model.strip(),
            "max_tokens": effective_max_tokens,
            "temperature": float(temperature),
            "messages": oai_messages,
            "response_format": {"type": "json_object"},
        }

        # Try with response_format; fall back without it on HTTP 400.
        try:
            data = await self._request("POST", self.messages_url, json_body=body)
        except AnthropicHTTPError as exc:
            if exc.status_code == 400:
                body.pop("response_format", None)
                data = await self._request("POST", self.messages_url, json_body=body)
            else:
                raise

        text = self._extract_text(data)
        # Strip reasoning blocks and markdown code fences before returning.
        text = _strip_think_blocks(text)
        text = self._strip_fences(text)
        raw_usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        usage: dict[str, int] = {}
        # Map OpenAI token keys to Anthropic-style keys
        prompt_tokens = raw_usage.get("prompt_tokens", 0)
        completion_tokens = raw_usage.get("completion_tokens", 0)
        usage["input_tokens"] = int(prompt_tokens or 0)
        usage["output_tokens"] = int(completion_tokens or 0)

        choices = data.get("choices", [])
        stop_reason = None
        message_id = None
        if choices and isinstance(choices[0], dict):
            stop_reason = choices[0].get("finish_reason")
        if isinstance(data.get("id"), str):
            message_id = data["id"]

        return AnthropicMessage(
            text=text,
            model=str(data.get("model") or model),
            stop_reason=stop_reason,
            message_id=message_id,
            usage=usage,
            raw=data,
        )

    def _extract_text(self, data: dict[str, Any]) -> str:
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise AnthropicResponseError("NVIDIA response missing choices list")
        choice = choices[0]
        if not isinstance(choice, dict):
            raise AnthropicResponseError("NVIDIA response choice is not an object")
        message = choice.get("message")
        if not isinstance(message, dict):
            raise AnthropicResponseError("NVIDIA response missing message object")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            # Some models return content in reasoning_content
            reasoning = message.get("reasoning_content")
            if isinstance(reasoning, str) and reasoning.strip():
                content = reasoning
            else:
                raise AnthropicResponseError("NVIDIA response contained no text content")
        return content

    @staticmethod
    def _strip_fences(text: str) -> str:
        """Strip markdown code fences from LLM output."""
        if not isinstance(text, str):
            return text
        # Remove ```json ... ``` or ``` ... ``` fences
        fenced = re.findall(r"```(?:json)?\s*(.*?)```", text, flags=re.IGNORECASE | re.DOTALL)
        if fenced:
            return fenced[0].strip()
        return text.strip()

    async def list_models(self, *, limit: int = 100) -> list[dict[str, Any]]:
        """Call ``GET {base}/models`` and return model metadata entries."""
        data = await self._request("GET", self.models_url, params={"limit": int(limit)})
        items = data.get("data")
        if not isinstance(items, list):
            raise AnthropicResponseError("NVIDIA models response missing data list")
        return [item for item in items if isinstance(item, dict)]


class JarvisAIClient(NvidiaNimClient):
    """JarvisAI Responses API client with the MAS client's normalized result shape."""

    provider_name = "jarvisai"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_JARVISAI_BASE_URL,
        fallback_models: list[str] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(api_key=api_key, base_url=base_url, **kwargs)
        self.fallback_models = [
            candidate.strip()
            for candidate in (fallback_models or [])
            if candidate.strip()
        ]

    def _headers(self) -> dict[str, str]:
        if not self._api_key:
            raise AnthropicConfigError("JARVISAI_API_KEY is not configured")
        return {
            "Authorization": f"Bearer {self._api_key}",
            "content-type": "application/json",
        }

    @property
    def messages_url(self) -> str:
        return f"{self.base_url}/responses"

    async def create_message(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 4096,
        temperature: float = 0.0,
        metadata: dict[str, Any] | None = None,
    ) -> AnthropicMessage:
        if not model or not model.strip():
            raise AnthropicConfigError("JarvisAI model must not be empty")
        input_items: list[dict[str, Any]] = []
        if system:
            input_items.append(
                {"role": "system", "content": [{"type": "input_text", "text": system}]}
            )
        for message in messages:
            input_items.append(
                {
                    "role": message.get("role", "user"),
                    "content": [
                        {"type": "input_text", "text": message.get("content", "")}
                    ],
                }
            )
        body: dict[str, Any] = {
            "input": input_items,
            "max_output_tokens": max(int(max_tokens or 0), 4096),
            "temperature": float(temperature),
            "stream": True,
            "text": {"format": {"type": "json_object"}},
        }
        if metadata:
            body["metadata"] = metadata
        candidates = list(dict.fromkeys([model.strip(), *self.fallback_models]))
        last_error: AnthropicError | None = None
        for candidate_model in candidates:
            body["model"] = candidate_model
            try:
                data, streamed_text = await self._stream_response(body)
            except AnthropicError as exc:
                last_error = exc
                continue

            text = data.get("output_text") or streamed_text
            if not isinstance(text, str) or not text.strip():
                output = data.get("output")
                parts: list[str] = []
                if isinstance(output, list):
                    for item in output:
                        if not isinstance(item, dict) or item.get("type") != "message":
                            continue
                        content = item.get("content")
                        if not isinstance(content, list):
                            continue
                        parts.extend(
                            block["text"]
                            for block in content
                            if isinstance(block, dict)
                            and block.get("type") in {"output_text", "text"}
                            and isinstance(block.get("text"), str)
                        )
                text = "\n".join(parts)
            if not isinstance(text, str) or not text.strip():
                last_error = AnthropicResponseError(
                    f"JarvisAI model {candidate_model} returned no text output"
                )
                continue

            usage_raw = data.get("usage") if isinstance(data.get("usage"), dict) else {}
            usage: dict[str, int] = {}
            for target, source in (("input_tokens", "input_tokens"), ("output_tokens", "output_tokens")):
                try:
                    usage[target] = int(usage_raw.get(source, 0) or 0)
                except (TypeError, ValueError):
                    usage[target] = 0

            return AnthropicMessage(
                text=_strip_think_blocks(text).strip(),
                model=str(data.get("model") or candidate_model),
                stop_reason=str(data.get("status")) if data.get("status") else None,
                message_id=str(data.get("id")) if data.get("id") else None,
                usage=usage,
                raw=data,
            )
        raise last_error or AnthropicTransportError("All configured JarvisAI models failed")

    async def _stream_response(
        self, body: dict[str, Any]
    ) -> tuple[dict[str, Any], str]:
        """Read the Responses API SSE stream, retrying transient transport/status failures."""
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout_seconds, transport=self.transport
                ) as client:
                    async with client.stream(
                        "POST", self.messages_url, headers=self._headers(), json=body
                    ) as response:
                        if response.status_code >= 400:
                            await response.aread()
                            retryable = response.status_code in RETRYABLE_STATUS
                            error = AnthropicHTTPError(
                                response.status_code,
                                self._extract_error_message(response),
                                retryable=retryable,
                            )
                            last_error = error
                            if retryable and attempt < self.max_retries:
                                await self._sleep(self._retry_after(response, attempt))
                                continue
                            raise error

                        final_data: dict[str, Any] = {}
                        text_parts: list[str] = []
                        event_data: list[str] = []
                        async for line in response.aiter_lines():
                            if line.startswith("data:"):
                                payload = line[5:].strip()
                                if payload and payload != "[DONE]":
                                    event_data.append(payload)
                                continue
                            if line or not event_data:
                                continue
                            event_text = "\n".join(event_data)
                            event_data.clear()
                            try:
                                event = json.loads(event_text)
                            except json.JSONDecodeError:
                                continue
                            if not isinstance(event, dict):
                                continue
                            event_type = str(event.get("type") or "")
                            if event_type == "response.output_text.delta":
                                delta = event.get("delta")
                                if isinstance(delta, str):
                                    text_parts.append(delta)
                            elif event_type in {"response.completed", "response.done"}:
                                candidate = event.get("response")
                                if isinstance(candidate, dict):
                                    final_data = candidate
                            elif event_type in {"response.failed", "error"}:
                                candidate = event.get("response")
                                error = event.get("error")
                                detail = "JarvisAI Responses API generation failed"
                                if isinstance(error, dict):
                                    detail = str(error.get("message") or error.get("code") or detail)
                                elif isinstance(candidate, dict):
                                    nested = candidate.get("error")
                                    if isinstance(nested, dict):
                                        detail = str(nested.get("message") or nested.get("code") or detail)
                                raise AnthropicResponseError(self._redact(detail))
                        if event_data:
                            try:
                                event = json.loads("\n".join(event_data))
                            except json.JSONDecodeError:
                                event = None
                            if isinstance(event, dict):
                                candidate = event.get("response")
                                if event.get("type") in {"response.completed", "response.done"} and isinstance(candidate, dict):
                                    final_data = candidate
                        if not final_data:
                            final_data = {}
                        return final_data, "".join(text_parts)
            except httpx.HTTPError as exc:
                last_error = AnthropicTransportError(
                    self._redact(f"JarvisAI Responses request failed: {type(exc).__name__}")
                )
                if attempt < self.max_retries:
                    await self._backoff(attempt)
                    continue
                raise last_error from None
        raise last_error or AnthropicTransportError("JarvisAI Responses request failed")


class FailoverClient:
    """Try the primary provider first and switch to the backup on provider errors."""

    provider_name = "nvidia+jarvisai"

    def __init__(
        self,
        primary: Any,
        *,
        backup: Any | None = None,
        backup_model: str = "",
    ) -> None:
        self.primary = primary
        self.backup = backup
        self.backup_model = backup_model.strip()
        self.last_provider = getattr(primary, "provider_name", "unknown")
        self._prefer_backup = False

    def prefer_backup(self) -> bool:
        """Route subsequent calls to the backup after an invalid primary answer."""
        if self.backup is None:
            return False
        self._prefer_backup = True
        return True

    async def create_message(self, *, model: str, **kwargs: Any) -> AnthropicMessage:
        if self._prefer_backup and self.backup is not None:
            try:
                result = await self.backup.create_message(
                    model=self.backup_model or model, **kwargs
                )
            except AnthropicError as backup_error:
                self._prefer_backup = False
                # A failed preferred backup should not prevent retrying the primary.
            else:
                self.last_provider = getattr(self.backup, "provider_name", "backup")
                return result

        primary_model = model
        if getattr(self.primary, "provider_name", "") == "jarvisai":
            primary_model = self.backup_model or model
        try:
            result = await self.primary.create_message(model=primary_model, **kwargs)
        except AnthropicError as primary_error:
            if self.backup is None:
                raise
            self._prefer_backup = True
            try:
                result = await self.backup.create_message(
                    model=self.backup_model or model, **kwargs
                )
            except AnthropicError as backup_error:
                raise AnthropicTransportError(
                    "Primary and backup AI providers both failed: "
                    f"{type(primary_error).__name__}; {type(backup_error).__name__}: "
                    f"{str(backup_error)[:240]}"
                ) from primary_error
            self.last_provider = getattr(self.backup, "provider_name", "backup")
            return result
        self.last_provider = getattr(self.primary, "provider_name", "primary")
        self._prefer_backup = False
        return result

    async def list_models(self, *, limit: int = 100) -> list[dict[str, Any]]:
        try:
            primary_models = await self.primary.list_models(limit=limit)
        except AnthropicError:
            primary_models = []
        if self.backup is None:
            if not primary_models:
                raise AnthropicTransportError("Configured AI provider model list is unavailable")
            return primary_models
        try:
            backup_models = await self.backup.list_models(limit=limit)
        except AnthropicError:
            backup_models = []
        combined: dict[str, dict[str, Any]] = {}
        for item in [*primary_models, *backup_models]:
            model_id = str(item.get("id") or item.get("name") or "")
            if model_id:
                combined.setdefault(model_id, item)
        if not combined:
            raise AnthropicTransportError("Both configured AI provider model lists are unavailable")
        return list(combined.values())
