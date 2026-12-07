"""Connect the team agents to the FastAPI investigation runtime."""

from copy import copy
from urllib.parse import urlsplit

import httpx

from ai.agents import LogAnalystAgent, build_registry as build_team_registry
from ai.interfaces import AgentRegistry
from ai.schemas.outputs import AgentInput, LogAnalystOutput

from app.core.config import get_settings
from app.integrations.soc_references import render_reference_context, retrieve_soc_references

OPENAI_HOST = "api.openai.com"


def _validated_chat_url(base_url: str) -> tuple[str, bool]:
    """Return (chat completions URL, is_openai). Never echoes the URL in errors (it may hold secrets)."""
    parts = urlsplit(base_url.strip())
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("LLM_BASE_URL must be an https URL without embedded credentials")
    return base_url.strip().rstrip("/") + "/chat/completions", parts.hostname == OPENAI_HOST


class OpenAILogAnalystModel:
    """Chat Completions client for OpenAI and OpenAI-compatible providers such as Groq.

    OpenAI:  LLM_BASE_URL=https://api.openai.com/v1
    Groq:    LLM_BASE_URL=https://api.groq.com/openai/v1   (keep the /openai/v1 suffix)
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float,
        base_url: str = "https://api.openai.com/v1",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._url, self._is_openai = _validated_chat_url(base_url)

    def invoke(self, prompt: str, response_format: dict | None = {"type": "json_object"}) -> str:
        body = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
        }
        if response_format:
            body["response_format"] = response_format
        if self._is_openai:
            body["store"] = False  # OpenAI-only parameter; other providers may reject it
        try:
            response = httpx.post(
                self._url,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=body,
                timeout=self._timeout,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(f"Log Analyst provider returned HTTP {exc.response.status_code}") from None
        except (httpx.RequestError, KeyError, IndexError, TypeError, ValueError):
            raise RuntimeError("Log Analyst provider did not return a usable response") from None
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Log Analyst provider returned no text")
        return content


class GroundedLogAnalyst(LogAnalystAgent):
    def analyze(self, agent_input: AgentInput) -> LogAnalystOutput:
        references = retrieve_soc_references(event.event_category for event in agent_input.events)
        # Keep the shared agent's prompt unchanged across concurrent investigations.
        analyst = copy(self)
        analyst.system_prompt += "\n\n" + render_reference_context(references)
        return LogAnalystAgent.analyze(analyst, agent_input)


def build_registry() -> AgentRegistry:
    settings = get_settings()
    key = settings.llm_api_key.get_secret_value().strip() if settings.llm_api_key else ""
    registry = build_team_registry()
    if not key or key.startswith("replace-with-"):
        return registry
    if settings.llm_provider.casefold() != "openai":
        raise ValueError(
            "The production registry requires LLM_PROVIDER=openai "
            "(any OpenAI-compatible API, selected with LLM_BASE_URL)"
        )
    registry.register(
        "log_analyst",
        GroundedLogAnalyst(
            llm=OpenAILogAnalystModel(
                key, settings.llm_model, settings.llm_timeout_seconds, settings.llm_base_url
            ),
            max_retries=settings.llm_max_retries,
        ),
    )
    return registry
