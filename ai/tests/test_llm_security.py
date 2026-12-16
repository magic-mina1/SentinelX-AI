"""Unit tests for LLM URL/SSRF hardening and credential redaction.

No network access: URL validation is static and intentionally offline.
"""
from __future__ import annotations

import pytest

from ai.llm_security import (
    OPENAI_DEFAULT_BASE_URL,
    PROVIDER_PRESETS,
    resolve_llm_base_url,
    sanitize_error_message,
    validate_llm_base_url,
)

PUBLIC_URLS = [
    OPENAI_DEFAULT_BASE_URL,
    PROVIDER_PRESETS["openrouter"],
    PROVIDER_PRESETS["groq"],
    PROVIDER_PRESETS["gemini"],
    PROVIDER_PRESETS["github"],
    "https://llm-gateway.example.com:8443/v1",
    "  https://api.groq.com/openai/v1  ",
]


@pytest.mark.parametrize("url", PUBLIC_URLS)
def test_public_https_urls_are_accepted(url: str) -> None:
    assert validate_llm_base_url(url) == url.strip()


@pytest.mark.parametrize(
    "url",
    [
        "",
        "api.groq.com/openai/v1",
        "http://api.openai.com/v1",
        "http://localhost:11434/v1",
        "ftp://api.groq.com/openai/v1",
        "file:///etc/passwd",
        "https://",
        "https:///v1",
        "https://api.groq.com/openai/v1?token=1",
        "https://api.groq.com/openai/v1#fragment",
        "https://api.groq.com\\@127.0.0.1/v1",
        "https://api.groq.com/openai/v1\nInjected: yes",
        "https://user:topsecret@api.groq.com/openai/v1",
    ],
)
def test_insecure_or_malformed_urls_are_rejected_without_echoing_them(url: str) -> None:
    with pytest.raises(ValueError) as exc:
        validate_llm_base_url(url)
    assert "https" in str(exc.value)
    assert "topsecret" not in str(exc.value)
    if "api.groq.com" in url:
        assert "api.groq.com" not in str(exc.value)


@pytest.mark.parametrize(
    "url",
    [
        "https://localhost/v1",
        "https://localhost.localdomain/v1",
        "https://127.0.0.1/v1",
        "https://127.1/v1",
        "https://2130706433/v1",
        "https://0x7f000001/v1",
        "https://0x7f.0.0.1/v1",
        "https://0.0.0.0/v1",
        "https://10.0.0.1/v1",
        "https://10.255.255.254/v1",
        "https://100.64.0.1/v1",
        "https://169.254.169.254/latest/meta-data",
        "https://172.16.0.1/v1",
        "https://172.31.255.254/v1",
        "https://192.168.0.1/v1",
        "https://192.168.255.254/v1",
        "https://[::1]/v1",
        "https://[::ffff:127.0.0.1]/v1",
        "https://[fc00::1]/v1",
        "https://[fe80::1]/v1",
        "https://metadata.google.internal/computeMetadata/v1",
        "https://service.internal/v1",
        "https://printer.local/v1",
        "https://127.0.0.1.nip.io/v1",
        "https://attacker.169.254.169.254.sslip.io/v1",
        "https://localhost.localtest.me/v1",
    ],
)
def test_ssrf_private_loopback_link_local_and_metadata_targets_are_rejected(url: str) -> None:
    with pytest.raises(ValueError):
        validate_llm_base_url(url)


def test_provider_alias_selects_preset_only_when_base_url_is_default() -> None:
    assert resolve_llm_base_url("openrouter", OPENAI_DEFAULT_BASE_URL) == (
        PROVIDER_PRESETS["openrouter"]
    )
    assert resolve_llm_base_url("GROQ", "") == PROVIDER_PRESETS["groq"]
    assert resolve_llm_base_url("github-models", OPENAI_DEFAULT_BASE_URL) == (
        PROVIDER_PRESETS["github"]
    )
    explicit = "https://proxy.example.com/v1"
    assert resolve_llm_base_url("openai", explicit) == explicit
    assert resolve_llm_base_url("openrouter", explicit) == explicit


def test_unknown_provider_is_rejected_without_echoing_configuration() -> None:
    with pytest.raises(ValueError) as exc:
        resolve_llm_base_url("somethingelse", "https://api.example.com/v1")
    assert "LLM_PROVIDER" in str(exc.value)
    assert "api.example.com" not in str(exc.value)


def test_sanitize_error_message_redacts_common_credentials_and_truncates() -> None:
    raw = (
        "Authorization: Bearer abc123def456ghi789 "
        "api_key=super-secret-value token: another-value "
        "sk-test-SECRET-do-not-leak"
    )
    cleaned = sanitize_error_message(raw, 120)
    assert "abc123def456ghi789" not in cleaned
    assert "super-secret-value" not in cleaned
    assert "another-value" not in cleaned
    assert "SECRET-do-not-leak" not in cleaned
    assert "[REDACTED]" in cleaned
    assert len(cleaned) <= 120


def test_sanitize_error_message_redacts_explicit_unmatched_secrets() -> None:
    cleaned = sanitize_error_message(
        "provider rejected custom-token-1234567890",
        secrets=("custom-token-1234567890",),
    )
    assert "custom-token-1234567890" not in cleaned
    assert "[REDACTED]" in cleaned


def test_sanitize_error_message_collapses_traceback_lines() -> None:
    cleaned = sanitize_error_message("first line\nsecond line\r\nthird line")
    assert cleaned == "first line second line third line"
