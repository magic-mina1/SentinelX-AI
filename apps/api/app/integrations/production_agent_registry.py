"""Connect the team agents to the FastAPI investigation runtime."""

import httpx

from ai.agents.incident_analyst import incident_analyst
from ai.agents.log_analyst import LogAnalystAgent
from ai.agents.response_advisor import response_advisor
from ai.agents.threat_hunter import threat_hunter
from ai.contracts.agents.correlation_agent import correlation_agent
from ai.interfaces import AgentRegistry

from app.core.config import get_settings


class OpenAILogAnalystModel:
    def __init__(self, api_key: str, model: str, timeout: float) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    def invoke(self, prompt: str) -> str:
        try:
            response = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                    "store": False,
                },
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


def build_registry() -> AgentRegistry:
    settings = get_settings()
    if settings.llm_provider.casefold() != "openai":
        raise ValueError("The production registry requires LLM_PROVIDER=openai")
    key = settings.llm_api_key.get_secret_value().strip() if settings.llm_api_key else ""
    if not key or key.startswith("replace-with-"):
        raise ValueError("LLM_API_KEY is required for the production Log Analyst")
    return AgentRegistry(
        log_analyst=LogAnalystAgent(
            llm=OpenAILogAnalystModel(key, settings.llm_model, settings.llm_timeout_seconds),
            max_retries=settings.llm_max_retries,
        ),
        correlation_agent=correlation_agent,
        threat_hunter=threat_hunter,
        incident_analyst=incident_analyst,
        response_advisor=response_advisor,
    )
