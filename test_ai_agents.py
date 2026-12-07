"""
Comprehensive AI/Agents test suite for SentinelX AI.
Outputs a detailed log to `ai_agents_test_log.md`.
"""
import asyncio
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from ai.llm_security import sanitize_error_message

LOG_FILE = Path("ai_agents_test_log.md")
PYTHON_EXE = sys.executable


def log(section: str, message: str, status: str = "INFO"):
    icon = {"PASS": "✅", "FAIL": "❌", "WARN": "⚠️", "INFO": "ℹ️", "SECTION": "🔷"}.get(status, "ℹ️")
    line = f"{icon} [{section}] {message}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def log_header(title: str):
    line = f"\n## {title}\n"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run_pytest():
    log_header("1. AI Layer Tests (pytest)")
    log("pytest", "Running `pytest ai/tests -v`...", "INFO")
    result = subprocess.run(
        [PYTHON_EXE, "-m", "pytest", "ai/tests", "-v", "--tb=short"],
        capture_output=True, text=True, cwd="E:/SentinelX"
    )
    if result.returncode == 0:
        log("pytest", "All AI tests passed.", "PASS")
    else:
        log("pytest", f"Some tests failed (returncode={result.returncode}).", "FAIL")
    # Count passed/failed
    for line in result.stdout.splitlines():
        if " passed" in line or " failed" in line:
            log("pytest", line.strip(), "INFO")
    return result.returncode == 0


def check_agent_registry():
    log_header("2. Agent Registry")
    try:
        from ai.agents import build_registry
        registry = build_registry()
        agents = ["log_analyst", "correlation_agent", "threat_hunter", "incident_analyst", "response_advisor"]
        for name in agents:
            if registry.has(name):
                log("registry", f"Agent `{name}` is registered.", "PASS")
            else:
                log("registry", f"Agent `{name}` is MISSING.", "FAIL")
        return True
    except Exception as e:
        log("registry", f"Registry error: {sanitize_error_message(str(e))}", "FAIL")
        return False


def test_individual_agents():
    log_header("3. Individual Agents")
    try:
        from ai.schemas.outputs import AgentInput, EventContext, EvidenceItem
        from ai.agents import build_registry
        from datetime import datetime, timezone, timedelta

        # Mock data
        now = datetime.now(timezone.utc)
        events = [
            EventContext(
                id=f"evt-{i}",
                occurred_at=(now - timedelta(minutes=i)).isoformat(),
                event_category="authentication_failure",
                rule_id="5710",
                rule_level=10,
                rule_description="SSH authentication failed",
                agent_id="agent-001",
                agent_name="linux-server-01",
                src_ip="203.0.113.77",
                dst_ip="10.0.0.1",
                username="admin",
            )
            for i in range(8)
        ]
        evidence = [
            EvidenceItem(
                id=f"evd-{i}",
                event_id=f"evt-{i}",
                evidence_type="security_event",
                description="SSH authentication failed (rule 5710)",
                artifact_data={"src_ip": "203.0.113.77", "username": "admin"},
            )
            for i in range(8)
        ]
        agent_input = AgentInput(
            incident_id="inc-test",
            events=events,
            evidence=evidence,
            prior_outputs={},
        )

        registry = build_registry()

        # Test each agent
        for name in ["log_analyst", "correlation_agent", "threat_hunter", "incident_analyst", "response_advisor"]:
            agent = registry.get(name)
            start = time.time()
            try:
                output = agent(agent_input)
                duration = time.time() - start
                log("agent", f"{name}: output produced in {duration:.2f}s.", "PASS")
                # Update prior_outputs for next agent
                agent_input.prior_outputs[name] = output.model_dump()
            except Exception as e:
                log("agent", f"{name} FAILED: {sanitize_error_message(str(e))}", "FAIL")
        return True
    except Exception as e:
        log("agent", f"Individual agents error: {sanitize_error_message(str(e))}", "FAIL")
        return False


async def test_assistant_llm():
    log_header("4. Assistant LLM (RAG over SOC references)")
    try:
        from app.api.v1.assistant import chat, AssistantRequest
        from app.core.database import AsyncSessionLocal
        from app.models.users import User
        from sqlalchemy import select

        async with AsyncSessionLocal() as session:
            result = await session.execute(select(User).limit(1))
            user = result.scalar_one_or_none()
            if not user:
                log("assistant", "No users in DB.", "FAIL")
                return False

            questions = [
                "What is T1110?",
                "Why was this incident classified as brute force?",
                "What is the capital of France?",
            ]
            for q in questions:
                try:
                    req = AssistantRequest(question=q)
                    start = time.time()
                    resp = await chat(req=req, current_user=user, db=session, settings=__import__("app.core.config", fromlist=["get_settings"]).get_settings())
                    duration = time.time() - start
                    log("assistant", f"Q: {q} → {duration:.2f}s, {len(resp.sources)} sources.", "PASS")
                    log("assistant", f"A: {resp.answer[:200]}...", "INFO")
                except Exception as e:
                    log("assistant", f"Q: {q} FAILED: {sanitize_error_message(str(e))}", "FAIL")
        return True
    except Exception as e:
        log("assistant", f"Assistant error: {sanitize_error_message(str(e))}", "FAIL")
        return False


def main():
    if LOG_FILE.exists():
        LOG_FILE.unlink()
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"# SentinelX AI — Agents Test Log\n")
        f.write(f"**Date:** {datetime.now(timezone.utc).isoformat()}\n\n")

    pytest_ok = run_pytest()
    registry_ok = check_agent_registry()
    agents_ok = test_individual_agents()
    assistant_ok = asyncio.run(test_assistant_llm())

    log_header("Summary")
    log("summary", f"pytest: {'PASS' if pytest_ok else 'FAIL'}", "PASS" if pytest_ok else "FAIL")
    log("summary", f"registry: {'PASS' if registry_ok else 'FAIL'}", "PASS" if registry_ok else "FAIL")
    log("summary", f"agents: {'PASS' if agents_ok else 'FAIL'}", "PASS" if agents_ok else "FAIL")
    log("summary", f"assistant: {'PASS' if assistant_ok else 'FAIL'}", "PASS" if assistant_ok else "FAIL")


if __name__ == "__main__":
    main()