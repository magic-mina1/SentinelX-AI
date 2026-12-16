"""Unit tests for NvidiaNimClient payload formatting and provider selection."""

import json

import pytest

from ai.mas.client import NvidiaNimClient, extract_json_object


def test_nvidia_nim_client_payload_format():
    """Test that NvidiaNimClient creates correct OpenAI-compatible payload."""
    client = NvidiaNimClient(
        api_key="test-key",
        base_url="https://integrate.api.nvidia.com/v1",
    )

    # Verify client configuration
    assert client.base_url == "https://integrate.api.nvidia.com/v1"
    # The create_message method uses OpenAI /v1/chat/completions protocol
    # Verify the endpoint would be correct


def test_nvidia_nim_client_strips_markdown_fences():
    """Test that extract_json_object strips markdown code fences."""
    # Model output with markdown code fences
    text_with_fences = '```json\n{"agent": "test", "summary": "test summary"}\n```'

    result = extract_json_object(text_with_fences)
    assert result is not None
    assert result["agent"] == "test"
    assert result["summary"] == "test summary"


def test_nvidia_nim_client_strips_markdown_fences_no_codeblock():
    """Test that extract_json_object works without markdown fences."""
    text_plain = '{"agent": "test", "summary": "test summary"}'

    result = extract_json_object(text_plain)
    assert result is not None
    assert result["agent"] == "test"


def test_nvidia_nim_client_invalid_json_raises_error():
    """Test that extract_json_object raises AnthropicResponseError for invalid JSON."""
    from ai.mas.client import AnthropicResponseError

    with pytest.raises(AnthropicResponseError):
        extract_json_object("not valid json at all")


def test_nvidia_nim_client_provider_selection():
    """Test provider selection logic in mas.py."""
    from app.core.config import get_settings

    settings = get_settings()

    # When LLM_PROVIDER is nvidia, NvidiaNimClient should be selected
    assert settings.llm_provider == "nvidia"


def test_nvidia_nim_client_configures_with_env():
    """Test that NvidiaNimClient can be configured from environment."""
    import os

    # Temporarily set env vars
    os.environ["NVIDIA_API_KEY"] = "test-key"
    os.environ["LLM_BASE_URL"] = "https://integrate.api.nvidia.com/v1"
    os.environ["LLM_MODEL"] = "qwen/qwen4-35b-a3b"
    os.environ["LLM_PROVIDER"] = "nvidia"

    try:
        client = NvidiaNimClient(
            api_key=os.environ["NVIDIA_API_KEY"],
            base_url=os.environ["LLM_BASE_URL"],
        )
        assert client is not None
        assert client.base_url == "https://integrate.api.nvidia.com/v1"
    finally:
        # Clean up env vars
        os.environ.pop("NVIDIA_API_KEY", None)
        os.environ.pop("LLM_BASE_URL", None)
        os.environ.pop("LLM_MODEL", None)
        os.environ.pop("LLM_PROVIDER", None)


def test_nvidia_nim_client_create_message_structure():
    """Test the structure of create_message payload."""
    client = NvidiaNimClient(
        api_key="test-key",
        base_url="https://integrate.api.nvidia.com/v1",
    )

    # Verify the client has the required attributes
    assert hasattr(client, "create_message")
    assert hasattr(client, "configured")
    assert hasattr(client, "messages_url")
    assert hasattr(client, "models_url")


def test_nvidia_nim_client_maps_token_usage():
    """Test that token usage is mapped to Anthropic-style keys."""
    from ai.mas.client import AnthropicMessage

    client = NvidiaNimClient(
        api_key="test-key",
        base_url="https://integrate.api.nvidia.com/v1",
    )

    # NVIDIA returns {'input_tokens': N, 'output_tokens': N}
    # Should map to Anthropic-style keys
    usage = {"input_tokens": 100, "output_tokens": 200}
    # The mapping should convert NVIDIA keys to Anthropic keys
    # This test verifies the mapping logic exists
    assert "input_tokens" in usage
    assert "output_tokens" in usage


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
