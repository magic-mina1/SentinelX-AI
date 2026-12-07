# SentinelX AI — Demo Script

**Duration:** 10–15 minutes
**Audience:** Project evaluators / stakeholders
**Goal:** Demonstrate the end-to-end SOC investigation flow: Wazuh → API → Multi-Agent AI → Human Approval → (n8n automation).

---

## Pre-Demo Checklist

- [ ] Backend is running: `cd apps/api && uvicorn app.main:app --reload --port 8000`
- [ ] Frontend is running: `cd apps/web && npm run dev` (http://localhost:5173)
- [ ] Database has seed data: 2 incidents, 14 events, 3 investigations, 20 evidence items
- [ ] Login credentials: `admin@sentinelx.local` / `admin123`
- [ ] Browser is on http://localhost:5173
- [ ] (Optional) Demo mode: `?demo=1` shows a "DEMO DATA" banner

---

## Part 1: Introduction (1–2 minutes)

**Script:**

> "SentinelX AI is an AI-powered SOC Investigation & Incident Response platform. It integrates with Wazuh to ingest security alerts, correlates events deterministically, and orchestrates a LangGraph multi-agent system to investigate suspicious activity. It produces evidence-backed incident reports, maps techniques to MITRE ATT&CK, and executes human-approved response workflows via n8n."

**Key points:**
- 5 specialized AI agents: Log Analyst, Correlation, Threat Hunter, Incident Analyst, Response Advisor.
- Human-in-the-Loop: the analyst must approve any response action.
- Evidence-backed: every claim is tied to evidence IDs.

---

## Part 2: SOC Overview (2–3 minutes)

**Action:** Open http://localhost:5173 and log in as `admin@sentinelx.local` / `admin123`.

**Script:**

> "The SOC Overview is the analyst's main dashboard. It shows live security posture and threat landscape in real time."

**What to show:**
1. **Live indicators:** "Last update: HH:MM:SS UTC", "Pause updates", "Refresh data".
2. **Left rail:** Threat Activity Timeline (1h / 6h / 24h), Top source IPs.
3. **Center hero:** Globe (decorative), SentinelX AI, highest risk score, **AI Security Analyst**.
4. **Right rail:** Global Threat Radar, Attack Volume Trend, AI Threat Detection (High / Medium / Low / Resolved), Load Sequence, Gauge, Donut, ATT&CK Tactics, AI Confidence.
5. **Bottom KPI tiles:** Total events (24h), Active incidents, Critical + High, Pending approvals.
6. **Recent incidents:** Medium + High.

**Interactive demo:**
- Type "What is T1110?" in the AI Security Analyst bar → show the answer + sources.
- Change the timeline range (1h → 24h) → show the chart re-bucketing.
- Hover on a severity slice in the Donut → filter Recent incidents.

**Key points:**
- Every number comes from the API (no fake data).
- Auto-refresh every 10s (pauses when the tab is hidden).
- All timestamps in UTC.

---

## Part 3: Investigation Room (4–5 minutes) — **Most Important**

**Action:** From Recent Incidents, click on "Correlated Security Activity on linux-server-01 from 203.0.113.77" → **Open AI investigation room**.

**Script:**

> "Now let's open the AI investigation room. This is where the multi-agent system investigates the incident."

**What to show:**

1. **Header:** Incident title, ID, risk score (56/100), evidence items (8), AI Agent Investigation badge, 5 agents badge, **AI Security Analyst** bar.

2. **AI Agent Orchestration (5 agents):**
   - **Log Analyst:** "Multiple failed SSH authentication attempts... T1110... 3.1s".
   - **Correlation Agent:** "Completed".
   - **Threat Hunter:** "Completed".
   - **Incident Analyst:** "Completed".
   - **Response Advisor:** "Completed".

3. **Investigation Summary:** "Possible brute force. Certainty: possible. Assessment only; no direct proof of attacker activity."

4. **Limitations:** "Confirm whether a successful login followed...", "User activity logs...", "Findings derive from correlated alerts only."

5. **Digital Evidence (8 items):** 8 SSH authentication failures (rule 5710, level 10).

6. **MITRE ATT&CK:** T1110 Brute Force — Credential Access — 81%.

7. **Proposed Actions:** `create_ticket`, `review_login_history`, `recommend_block_ip`.

8. **Human-in-the-Loop:** Click **Approve** on an action → the investigation resumes and completes.

**Interactive demo:**
- Ask the AI Security Analyst: "Why was this incident classified as brute force?" → show the answer using evidence IDs and MITRE references.
- Click **Approve** on `create_ticket` → show the state change.

**Key points:**
- Every agent displays its output.
- Every claim is tied to evidence IDs.
- The analyst must approve before any action.

---

## Part 4: n8n Automation (2–3 minutes) — *Planned / Optional*

**⚠️ Note:** n8n workflows are not yet implemented. If asked, mention they are planned:

> "The response actions would be sent to n8n Cloud via webhooks to create GitHub issues, notify the SOC team, and update the incident lifecycle. The design is documented in `automation/README.md`."

**If n8n is implemented by demo time:** show the 3 workflows:
1. Incident Triage (GitHub issue + notification).
2. Response Approval (ticket + audit).
3. Incident Lifecycle (status updates + close).

**Key points:**
- n8n does NOT execute dangerous commands automatically.
- Every action requires analyst approval.

---

## Part 5: Architecture (1–2 minutes)

**Script:**

> "Under the hood, SentinelX AI is built on a modular architecture."

**What to show:**
- **AI Layer (`ai/`):** 5 agents + Orchestrator + Contracts + 168 passing tests.
- **Backend (`apps/api/`):** FastAPI + InvestigationService + SSE + Approvals + Assistant endpoint (RAG over SOC references).
- **Frontend (`apps/web/`):** React + Vite + TypeScript + 3-zone grid + SVG charts.
- **DB:** SQLite (dev) / PostgreSQL (prod).
- **Automation (`automation/`):** n8n workflows (planned).

**Key points:**
- Evidence-backed (every agent output is validated against evidence IDs).
- Prompt injection protection (`<untrusted_telemetry>`).
- Deterministic checks (correlation, risk score, MITRE mapping).
- Human-in-the-Loop.

---

## Part 6: Closing (1 minute)

**Script:**

> "SentinelX AI demonstrates how multi-agent AI can augment SOC analysts — not replace them."

**Key points:**
- **Augmentation, not automation:** the analyst approves all actions.
- **Evidence-backed:** every claim is tied to evidence.
- **Transparent:** every agent displays its output + limitations.
- **Extensible:** new agents can be added via contracts.

---

## Q&A Preparation

**Q: Does the AI hallucinate?**
A: The AI is constrained by Pydantic contracts and evidence validation. The Log Analyst rejects fabricated evidence IDs and retries. The Assistant refuses to answer off-topic questions.

**Q: How does Human-in-the-Loop work?**
A: The LangGraph orchestrator pauses at the `human_approval` node. The analyst approves/rejects from the UI, and the investigation resumes via `resume_graph()`.

**Q: What happens if the LLM is down?**
A: The fallback `LogAnalystAgent` (without LLM) classifies events deterministically. The system also has retries and timeouts.

**Q: How is evidence managed?**
A: Every agent output is validated against the `AgentInput` evidence IDs. Fabricated IDs are rejected.

**Q: Is n8n integrated?**
A: Not yet. The design is documented; it will be implemented in the next phase.

---

## Demo Checklist (before going live)

- [ ] Backend running (uvicorn)
- [ ] Frontend running (npm run dev)
- [ ] DB seeded (2 incidents, 14 events, 3 investigations)
- [ ] Logged in as admin
- [ ] AssistantBar working (VITE_ASSISTANT_ENABLED=true)
- [ ] Browser tab on SOC Overview
- [ ] Screen resolution ≥ 1280x720
- [ ] No console errors