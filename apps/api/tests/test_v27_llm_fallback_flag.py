"""v27 tests for LLM deterministic fallback on ENABLE_DEV_FALLBACK flag.

Tests verify that the ENABLE_DEV_FALLBACK flag gates deterministic fallback
behavior when LLM calls fail or are unavailable.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ai.agents.llm_backed import (
    LLMAgent,
    LLMInvalidOutputError,
    LLMRateLimitedError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from ai.mas.client import (
    AnthropicHTTPError,
    AnthropicMessage,
    AnthropicTransportError,
)
from ai.schemas.outputs import AgentInput


def _make_agent(*, enable_dev_fallback: bool) -> LLMAgent:
    return LLMAgent(
        role="log_analyst",
        client=MagicMock(),
        model="claude-sonnet-4-5",
        max_tokens=2048,
        enable_dev_fallback=enable_dev_fallback,
    )


def _message(text: str) -> AnthropicMessage:
    return AnthropicMessage(text=text, model="claude-sonnet-4-5", stop_reason="end_turn")


@pytest.fixture
def mock_agent() -> LLMAgent:
    """Create an LLMAgent with enable_dev_fallback=False."""
    return _make_agent(enable_dev_fallback=False)


@pytest.fixture
def mock_agent_fallback() -> LLMAgent:
    """Create an LLMAgent with enable_dev_fallback=True."""
    return _make_agent(enable_dev_fallback=True)


@pytest.fixture
def sample_input() -> AgentInput:
    """Create a minimal AgentInput for testing."""
    return AgentInput(incident_id="inc-001", events=[], evidence=[])


def _is_fallback(result: object) -> bool:
    return isinstance(result, dict) and result.get("_fallback") == "deterministic"


class TestLlmFallbackFlag:
    """Test ENABLE_DEV_FALLBACK gates deterministic fallback behavior."""

    @pytest.mark.asyncio
    async def test_llm_timeout_flag_false_raises_error(self, mock_agent, sample_input):
        """LLM timeout + flag=false -> raises LLMTimeoutError."""
        mock_agent.client.create_message = AsyncMock(
            side_effect=AnthropicTransportError("timeout")
        )
        with pytest.raises(LLMTimeoutError):
            await mock_agent(sample_input)

    @pytest.mark.asyncio
    async def test_llm_timeout_flag_true_returns_fallback(self, mock_agent_fallback, sample_input):
        """LLM timeout + flag=true -> returns deterministic fallback marker."""
        mock_agent_fallback.client.create_message = AsyncMock(
            side_effect=AnthropicTransportError("timeout")
        )
        result = await mock_agent_fallback(sample_input)
        assert _is_fallback(result)
        assert "timeout" in result["reason"].lower()

    @pytest.mark.asyncio
    async def test_rate_limited_flag_false_raises_error(self, mock_agent, sample_input):
        """LLM rate limited + flag=false -> raises LLMRateLimitedError."""
        mock_agent.client.create_message = AsyncMock(
            side_effect=AnthropicHTTPError(429, "rate limited")
        )
        with pytest.raises(LLMRateLimitedError):
            await mock_agent(sample_input)

    @pytest.mark.asyncio
    async def test_rate_limited_flag_true_returns_fallback(self, mock_agent_fallback, sample_input):
        """LLM rate limited + flag=true -> returns deterministic fallback marker."""
        mock_agent_fallback.client.create_message = AsyncMock(
            side_effect=AnthropicHTTPError(429, "rate limited")
        )
        result = await mock_agent_fallback(sample_input)
        assert _is_fallback(result)

    @pytest.mark.asyncio
    async def test_unavailable_flag_false_raises_error(self, mock_agent, sample_input):
        """LLM unavailable + flag=false -> raises LLMUnavailableError."""
        mock_agent.client.create_message = AsyncMock(
            side_effect=AnthropicHTTPError(503, "service unavailable")
        )
        with pytest.raises(LLMUnavailableError):
            await mock_agent(sample_input)

    @pytest.mark.asyncio
    async def test_unavailable_flag_true_returns_fallback(self, mock_agent_fallback, sample_input):
        """LLM unavailable + flag=true -> returns deterministic fallback marker."""
        mock_agent_fallback.client.create_message = AsyncMock(
            side_effect=AnthropicHTTPError(503, "service unavailable")
        )
        result = await mock_agent_fallback(sample_input)
        assert _is_fallback(result)

    @pytest.mark.asyncio
    async def test_invalid_output_flag_false_raises_error(self, mock_agent, sample_input):
        """LLM invalid output + flag=false -> raises LLMInvalidOutputError."""
        mock_agent.client.create_message = AsyncMock(return_value=_message("not-json"))
        with pytest.raises(LLMInvalidOutputError):
            await mock_agent(sample_input)

    @pytest.mark.asyncio
    async def test_invalid_output_flag_true_returns_fallback(self, mock_agent_fallback, sample_input):
        """LLM invalid output + flag=true -> returns deterministic fallback marker."""
        mock_agent_fallback.client.create_message = AsyncMock(return_value=_message("not-json"))
        result = await mock_agent_fallback(sample_input)
        assert _is_fallback(result)

    @pytest.mark.asyncio
    async def test_schema_validation_flag_false_raises_error(self, mock_agent, sample_input):
        """Schema validation failure + flag=false -> raises LLMInvalidOutputError."""
        mock_agent.client.create_message = AsyncMock(return_value=_message('{"unexpected": true}'))
        with pytest.raises(LLMInvalidOutputError):
            await mock_agent(sample_input)

    @pytest.mark.asyncio
    async def test_schema_validation_flag_true_returns_fallback(self, mock_agent_fallback, sample_input):
        """Schema validation failure + flag=true -> returns deterministic fallback marker."""
        mock_agent_fallback.client.create_message = AsyncMock(
            return_value=_message('{"unexpected": true}')
        )
        result = await mock_agent_fallback(sample_input)
        assert _is_fallback(result)

    @pytest.mark.asyncio
    async def test_repair_attempt_flag_false_raises_error_after_retry(self, mock_agent, sample_input):
        """LLM invalid output after repair attempt + flag=false -> raises LLMInvalidOutputError."""
        mock_agent.client.create_message = AsyncMock(return_value=_message("not-json"))
        with pytest.raises(LLMInvalidOutputError):
            await mock_agent(sample_input)
        assert mock_agent.client.create_message.await_count == 2

    @pytest.mark.asyncio
    async def test_repair_attempt_flag_true_returns_fallback_after_retry(
        self, mock_agent_fallback, sample_input
    ):
        """LLM invalid output + flag=true -> returns deterministic fallback marker."""
        mock_agent_fallback.client.create_message = AsyncMock(return_value=_message("not-json"))
        result = await mock_agent_fallback(sample_input)
        assert _is_fallback(result)
