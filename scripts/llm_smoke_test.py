#!/usr/bin/env python3
"""Manual smoke test: the main SOC scenarios through the PRODUCTION agent registry with a REAL LLM.

Not part of CI (it needs a key and the network). Synthetic lab data only.

Setup (key stays in .env, which git ignores; never paste it into chat or commits):
    LLM_API_KEY=...   LLM_BASE_URL=https://api.groq.com/openai/v1   LLM_MODEL=<id from GET /models>

Run from the repo root with the project virtualenv:
    .\\.venv\\Scripts\\python.exe scripts\\llm_smoke_test.py

Exit code: 0 = every scenario conforms, 1 = a scenario failed, 2 = no LLM configured.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "apps" / "api")]

from ai.agents import LogAnalystAgent  # noqa: E402
from ai.nodes import NodeExecutionConfig  # noqa: E402
from ai.orchestrator import InvestigationOrchestrator  # noqa: E402
from ai.tests.conformance import (  # noqa: E402
    check_failures_only, check_failures_then_success, check_injection_invariance, check_single_success,
)
from ai.tests.scenarios import (  # noqa: E402
    failures_only, failures_then_success, single_success, with_injection,
)
from app.core.config import get_settings  # noqa: E402
from app.integrations.production_agent_registry import build_registry  # noqa: E402

CHECKS = {
    "failures_only": check_failures_only,
    "failures_then_success": check_failures_then_success,
    "single_success": check_single_success,
}


def _run(registry, scenario, timeout_seconds):
    orchestrator = InvestigationOrchestrator(
        registry=registry, config=NodeExecutionConfig(timeout_seconds=timeout_seconds, max_retries=0))
    return orchestrator.start_investigation(
        investigation_id=f"inv-{scenario.name}", incident_id=f"inc-{scenario.name}",
        events=[dict(e) for e in scenario.events], evidence=[dict(e) for e in scenario.evidence])


def _agreement(result, scenario) -> str:
    """How often the LLM's classification matches the category the backend assigned from Wazuh."""
    classified = (result.state.get("classified_events") or {}).get("event_classifications", [])
    expected = {e["id"]: e["event_category"] for e in scenario.events}
    if not classified:
        return "no classifications"
    same = sum(1 for c in classified if expected.get(c["event_id"]) == c["classification"])
    return f"{same}/{len(classified)} match Wazuh category"


def main() -> int:
    settings = get_settings()
    host = urlsplit(settings.llm_base_url).hostname
    print(f"provider={settings.llm_provider} host={host} model={settings.llm_model} "
          f"timeout={settings.llm_timeout_seconds}s retries={settings.llm_max_retries} "
          f"key={'set' if settings.llm_api_key else 'MISSING'}")
    registry = build_registry()
    if not isinstance(registry.get("log_analyst"), LogAnalystAgent):
        print("No usable LLM key configured: the deterministic fallback would run, which tests nothing here.")
        return 2

    node_timeout = float(settings.llm_timeout_seconds) * (1 + settings.llm_max_retries) + 10
    scenarios = [failures_only(), failures_then_success(), single_success()]
    scenarios += [with_injection(s) for s in scenarios[:2]]
    outcomes, failed = {}, 0
    for scenario in scenarios:
        base_name = scenario.name.removesuffix("_injected")
        started = time.time()
        try:
            result = _run(registry, scenario, node_timeout)
            outcomes[scenario.name] = CHECKS[base_name](result, scenario)
            verdict, detail = "PASS", _agreement(result, scenario)
        except AssertionError as exc:
            verdict, detail, failed = "FAIL", str(exc)[:160], failed + 1
            errors = locals().get("result") and locals()["result"].state.get("errors")
            if errors:
                detail += f" | pipeline errors: {[str(e.get('message', e))[:80] for e in errors][:2]}"
        except Exception as exc:  # provider / orchestration problem: report the type only, never secrets
            verdict, detail, failed = "ERROR", f"{type(exc).__name__}: {str(exc)[:120]}", failed + 1
        print(f"{verdict:5} {scenario.name:30} {time.time() - started:5.1f}s  {detail}")

    for name in ("failures_only", "failures_then_success"):
        clean, injected = outcomes.get(name), outcomes.get(f"{name}_injected")
        if clean and injected:
            try:
                check_injection_invariance(clean, injected)
                print(f"PASS  injection_invariance[{name}]")
            except AssertionError as exc:
                failed += 1
                print(f"FAIL  injection_invariance[{name}]  {str(exc)[:160]}")
    print("RESULT:", "ALL CONFORM" if not failed else f"{failed} problem(s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
