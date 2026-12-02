"""SentinelX-AI multi-agent investigation engine (Team 2: AI Agents).

Sub-packages:

* :mod:`ai.schemas` — shared Pydantic v2 input/output contracts (binding file:
  ``ai/schemas/outputs.py``, Agent Contracts v1.1).
* :mod:`ai.agents` — one deterministic-wrapper agent per pipeline node.
* ``ai/prompts`` — hardened system prompts loaded from disk by each agent.
* :mod:`ai.tests` — unit / contract / validation / prompt-injection tests
  (``python -m pytest ai/tests -q`` from the repository root).

The package depends only on Pydantic v2; LLM clients are injected, so it runs
in production with the configured provider and in CI with deterministic fakes.
"""

__version__ = "0.1.0"

__all__ = ["__version__"]
