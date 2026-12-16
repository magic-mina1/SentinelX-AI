# STATE — v10 Complete Execution

- **Last updated:** 2026-12-16
- **Repository:** `C:\Users\Anton\SentinelX-AI`
- **Branch / HEAD at start:** `develop` / `23a1174`
- **Current phase:** v10 Phase 8 complete — E2E/browser verification + final artifacts (Phases 0–8 done)
- **Context status:** GREEN (F-11, live MAS, DOCX visual render remain BLOCKED as documented)

## Phase 0 — Baseline (before any v10 edit)

| Check | Result |
|---|---|
| `git status --short` | clean at start (HEAD `23a1174`) |
| API collection | `125 tests collected` |
| AI collection | `298 tests collected` |
| Total collected | **423** |
| Full suite | `423 passed in 62.69s` — 0 failed, 0 skipped |
| OpenAPI paths | 28 baseline |
| `.gitignore` | covers `sentinelx_dev.db`/`*.db`, `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `node_modules/` |
| Tracked `.env`-like files | only `.env.example`, `automation/.env.example` |
| Packages | No installs in v10. Installed `pytest 8.4.2`, `pytest-asyncio 0.26.0`; `argon2-cffi` absent; Playwright browsers absent |

## Phase Progress

| Phase | Status | Tests after phase | Commit / evidence |
|---|---|---|---|
| 0 Baseline | **GREEN** | 423 passed, 0 skip (62.69s) | `fdcc596` — baseline recorded, tree clean |
| 1 Security F-08/F-09/F-10 + F-11 blocked | **GREEN / F-11 BLOCKED** | 430 passed, 0 skip (59.51s) | `3efd69c` — trusted proxy IP resolution + audit IP, docs disabled in prod unless enabled, CSP/Permissions-Policy/no-store; new `tests/test_v10_security.py` (7). **F-11 BLOCKED pending approval** to install `pytest==9.2.0 pytest-asyncio==1.5.0` and bump `apps/api/requirements.txt` (currently pinned `<9.0.0` / `<1.0.0`); not installed. |
| 2 Security F-06/F-05/F-07 | **GREEN** | 436 passed, 0 skip (62.84s) | `0e226dc` — global API 300/60s/IP limiter + 429 envelope + `Retry-After`, login 5 failed/300s keyed IP+email, logout endpoint + `user_sessions` jti revocation, optional Argon2 (scrypt default), production bootstrap admin, SSE event IDs + `Last-Event-ID` resume + disconnect -> `partial`; new `tests/test_v10_phase2.py` (6) |
| 3 Report defects (b)-(g) | **GREEN** | 440 passed, 0 skip (74.77s) | `9fc5d73` — (b) dedupes response actions keeping best approval status; (c) PDF+DOCX 15 sections `A.`–`O.` with `[NOT AVAILABLE IN SOURCE DATA]` placeholders; (d) MITRE headers `Incident ID / Tactic / Technique / Technique ID / Confidence`; (e) pluralization + action labels (`recommend_block_ip` -> `Block IP`) + approval wording; (f) timeline reverse-chronological label; (g) compromise indicators -> +30 capped risk escalation, `likely_compromise`, synthesized `contain_host` pending action; HTML/script/control sanitization in service, PDF (incl. metadata), DOCX; new `tests/test_v10_phase3_reports.py` (4) |
| 4 Notifications/Search/Telemetry API | **GREEN** | 445 passed, 0 skip (105.80s), Ruff clean | commit below — `Notification`/`NotificationPreference` ORM + `NotificationService` fan-out respecting prefs with severity channel plan (critical: WhatsApp+SMS+Email, high: WhatsApp+Email, medium/low: Email), incident-created/escalated fan-out in ingestion; `/notifications` list/unread-count/PATCH read/POST read alias/read-all/preferences GET+PATCH/test-alert; `/search` across incidents/events/investigations/techniques with per-user rate limit; `/telemetry/status` live posture/event-rate; new `tests/test_v10_phase4_api.py` (5) |
| 5 Settings API | **GREEN** | 448 passed, 0 skip (99.97s), Ruff clean | `c06224e` — `PATCH /settings/profile` + `/auth/me` alias, `POST /settings/password` + `/auth/change-password` alias (verifies current, 12-char min, revokes other sessions), `GET /settings/sessions`, `DELETE /settings/sessions/{id}`, `POST /settings/sessions/revoke-others`; `ApiToken` ORM + `GET/POST /settings/tokens`, `DELETE /settings/tokens/{id}` (`sx_` raw token shown once, SHA-256 hash lookup, prefix, expiry, revocation, bearer auth in `get_current_user`); admin-only `GET/POST /settings/users`, `PATCH /settings/users/{id}` with self-lockout + last-admin guards; `GET /settings/export` excluding password/token hashes and raw tokens; admin-only `GET /audit-logs` + `/settings/audit-logs` with filters and audit writes for settings actions; new `tests/test_v10_phase5_settings.py` (3) |
| 6 Anthropic 4-agent MAS | **GREEN (mocked) / live BLOCKED** | 455 passed, 0 skip (102.03s), Ruff clean | commit below — `ai/mas/client.py` (Anthropic Messages API client, URL normalization stripping trailing `/v1` so `api.mwapi.dev/v1` and host-only both map to `/v1/messages` once, retries on 408/409/429/5xx, typed errors, API-key redaction), `ai/mas/schemas.py` (strict extra=forbid Pydantic outputs, `T\d{4}` technique IDs, actions permanently require approval, event-ID citation validation), `ai/mas/pipeline.py` (sequential 4 agents Telemetry/Forensics → Threat Intel/MITRE → Offensive/Pentest → Lead SOC Commander, prior outputs passed forward as untrusted data, `<untrusted_telemetry>` escaping, JSON extraction/repair, Arabic/English detection, no canned fallback); config `ANTHROPIC_*`; `MasRun` ORM/`mas_runs`; `MasService` persistence success+failed; `/api/v1/mas/status`, `/models`, `/analyze`, `/runs` (POST admin/analyst, GET list/detail viewer own-only); live check BLOCKED (no key); new `tests/test_v10_phase6_mas.py` (7) |
| 7 Frontend wiring | **GREEN** | `npx tsc --noEmit` exit 0; `npm run build` exit 0 (4.58s, dist 502 kB / gzip 144.57 kB) | `845818e` - B1 removed Globe from LanguageToggle; B2 removed duplicate Header user badge (Sidebar bottom profile retained); B3 PanelLeftClose/PanelLeftOpen toggles with title + aria-expanded + localStorage persistence, mobile overlay/Escape/body-lock retained; B4 custom shield/radar/neural BrandEmblem on Sidebar/Header/Login; B5 debounced live global search with grouped results, loading/empty/error, keyboard nav, click-through deep links (`IncidentCenter`/`LiveEvents`/`InvestigationRoom` read query params); B6 live notifications bell with numeric unread badge, list/read/read-all/view-all page, polling; B7 Settings wired: profile PATCH, password change, sessions list/revoke/revoke-others, API tokens create/one-time display/copy/revoke, notification prefs GET/PATCH + test-alert, admin RBAC users, export JSON, audit log table with filters/pagination; B8 Header live telemetry posture/event-rate from `/telemetry/status` (10s poll); B9 Anthropic 4-agent MAS page (`/mas`) with status, run form, verdict/actions/MITRE/agent trace, run history, `/notifications` page; B11 dark `--dim` -> 140,155,175 (6.99/6.43/6.64) and light `--dim` -> 71,85,105 (6.92/7.58/7.24), all >= AA 4.5; Header/Layout/Settings/ThemeContext converted to `.tsx` for strict typing; routes `/mas`, `/notifications` added |
| 8 Live verification / browser | **GREEN (E2E partial-blocked items documented)** | 491 passed, 0 failed (128.29s; excludes untracked WIP `test_v27_llm_fallback_flag.py` 10 passed/2 test-code failures), Ruff clean; `npx tsc --noEmit` 0; `npm run build` 0; Playwright desktop 19/19 + mobile 4/4 | `PHASE8_VERIFICATION.md`, `e2e_results.json`, `screenshots/01-*.png`–`12-*.png`; verification API 8123 + web 5273; visible Chrome launched |
| v12 Notifications 404 + Header telemetry | **GREEN** | API 157 → 161 passed (75.59s); `npx tsc --noEmit` exit 0; `npm run build` exit 0 | Option 1: stopped stale uvicorn PID 15704 on 8000 (verified `app.main:app` command line), started fresh backend on 8000 with same DB `C:\Users\Anton\SentinelX-AI\sentinelx_dev.db` (`DATABASE_URL=sqlite+aiosqlite:///C:/Users/Anton/SentinelX-AI/sentinelx_dev.db`, via `scripts/start_backend_8000.ps1`); vite proxy unchanged (default `http://localhost:8000`, env override kept). Header: removed `?? 'secure'`, loading `Loading…` / error `—` + title `Telemetry unavailable`, never shows System Secure before fetch; numeric rate kept (`0.0 events/sec`); `data-testid` + `data-posture`. NotificationsCenter: `Send Test Alert` -> `api.sendTestAlert` -> reload; error banner clears on action. New tests only: `apps/api/tests/test_v12_regressions.py` (4). Live Playwright (system Chrome) on 5173: no 404 text, alert row appeared, bell count > 0, header `Elevated Risk` / `0.0 events/sec`, sidebar count 1 with `Abdullah Hammad (Admin)`; screenshots `screenshots/v12/`, JSON `e2e_results_v12.json`. |

## Blocked / Approvals

- **F-11 pytest upgrade:** BLOCKED pending approval. Proposed: `.\.venv\Scripts\python.exe -m pip install "pytest==9.2.0" "pytest-asyncio==1.5.0"` and update `apps/api/requirements.txt` pins (`pytest>=9.2.0,<10.0.0`, `pytest-asyncio>=1.5.0,<2.0.0`). Not installed.
- **Playwright E2E / responsive screenshots:** BLOCKED pending approval (no Playwright package in `apps/web`, no browser binaries in `%LOCALAPPDATA%\ms-playwright`); will use installed Chrome visible launch for manual browser verification if approved.
- **Live Anthropic MAS call:** no `ANTHROPIC_*` keys in env key-name scan; mocked HTTP tests will verify pipeline; live check BLOCKED unless key configured.
- **DOCX visual rendering:** `soffice`/`libreoffice` absent; structural XML verification used.

## Safety Confirmations

- No push, no force-push; all commits local on `develop`.
- PID 14908 / port 8000 untouched.
- `apps/api/sentinelx_dev.db` not recreated or modified; tests use in-memory SQLite fixtures.
- No secret values printed, logged, or committed.
- Existing tests were not edited to pass.

## v14 — Real Wazuh Import

### Demo slice

- **Source rule content is unmodified real Wazuh alerts (rule IDs, IPs, descriptions). Timestamps rebased for display only so events_per_second > 0. If asked "are these real?", answer: content real, timestamps rebased for demo.**
- Imported 145 alerts from HuggingFace `kholil-lil/wazuh-alerts` (wrapped `input` JSON parsed; target rules 5710/5715/5712/5711/550/554/31101/31103/80700; dataset contained 5710×202, 31101×27, 5715×3). Posted through ingest endpoint so correlation + `fan_out_incident` ran. Top-up of 5 fresh alerts then 3 more so EPS > 0 live at verification.
- Existing 13 events (2026-12-08) + 1 high open incident are real. Posture elevated reflects that. EPS 0.0 reflected old timestamps; after demo import EPS > 0.
- Deleted fake `type='test_alert'` notifications (6 deleted). Backfilled one Notification per active user for the existing open high incident.
- Removed the "Send Test Alert" button from `NotificationsCenter.tsx` (backend `POST /notifications/test-alert` kept for tests only). Removed dead `sendTestAlert` function and `sendingTest` state setter references.
- Fixed `mas_service.py` corruption (restored from HEAD, re-applied Fix C `_merge_events`/`_resolve_inputs` merging both event and incident inputs).
- Fixed `mas.py`: restored `get_anthropic_client` dependency pattern, input resolution before 503 key check, `input_events` in 503 response, `_provider_from_base_url` with `urlsplit` import, `/analyze` corrected ordering (422 before 503). Final wrapper honors dependency overrides for tests.
- New tests only: `test_v14_posture_eps.py` (2: high→elevated, EPS 60s window). v12 already covered secure/critical. Fixed unused imports in `test_v13_mas.py` (allowed helper fix).
- Counts after: security_events 158 (13 original + 145 imported), incidents 2 (1 high open + 1 medium open; +1 correlated from import), notifications 6 (0 test_alert; 3 high backfill + 3 low incident.created from fan-out).
- EPS at verification: 0.07 events/sec (4 events last minute / 60s window). Posture: elevated (1 high open incident, 0 critical). Search "ssh": 7 results (2 incidents + 5 events).
- Backend pytest: 169 passed (≥161 required). Ruff F401,F841,E9: all passed. Frontend `npx tsc --noEmit` exit 0; `npm run build` exit 0.
- Playwright verified: header EPS>0, posture elevated, notifications real (no Send Test Alert button, no "Request failed"), live-events imported (rule 5710 visible), incident-center 2 open incidents, search ssh ≥1. Screenshots in `artifacts/quality-audit/screenshots/v14/`, JSON `artifacts/quality-audit/e2e_results_v14.json`.
- MAS live BLOCKED: `ANTHROPIC_API_KEY` absent from root `.env`; `mas/status -> configured=false` (provider `anthropic`, model `claude-sonnet-4-5`). User must add key to root `.env` and restart backend.
- Safety: exactly one backend restarted on port 8000 with same DB (root `sentinelx_dev.db` via `DATABASE_URL=sqlite+aiosqlite:///./sentinelx_dev.db`); Vite on 5173 left running. No push. No other servers touched.

## v14 redo — Phase A (root DB verification)
- DB (absolute): C:\Users\Anton\SentinelX-AI\sentinelx_dev.db
- Before redo import: security_events 158, incidents 2 (1 High open 615B1F3B/203.0.113.50, 1 Medium open xxx/8.220.202.246), notifications 6, users 3, test_alert 0
- Fresh import (scripts/import_wazuh_sample.py --limit 10 then 5+5 top-ups, timestamps rebased to now): security_events 178, incidents 2, notifications 6, users 3. New events joined existing Medium correlation (now 165 events).
- Backend restarted on 127.0.0.1:8000 with DATABASE_URL=sqlite+aiosqlite:///C:/Users/Anton/SentinelX-AI/sentinelx_dev.db (killed old PID 21224 which served apps/api DB with 8 events — that was the v14 first-run bug). Health 200, /auth/me = Abdullah Hammad (Admin), posture elevated.
- EPS is a snapshot: 60-second window. At import EPS 0.17, header 0.1 events/sec, API 0.08. After 60s EPS decays to 0.0 (confirmed: telemetry_after EPS 0.0, last_minute 0). This is expected, not a bug.
- Playwright (Chrome, 5173): soc-overview EPS>0 + elevated PASS; live-events rule 5710 PASS; incident-center 2 incidents PASS; reports builder lists both incidents PASS; notifications real, no Send Test Alert, no Request failed PASS; settings loads PASS; /mas not configured (ANTHROPIC_API_KEY missing) PASS; search ssh total 7 PASS. Note: /ai-investigation is not a route — real route is /investigation-room; wrong route redirects to /soc-overview. Deterministic fallback honest text lives in assistant.py (_deterministic_answer).
- Screenshots: artifacts/quality-audit/screenshots/v14-redo/ (header-live-eps.png, live-events-imported.png, notifications-real.png). JSON: artifacts/quality-audit/e2e_results_v14_redo.json
- Uncommitted v14 files found at start and committed in Phase A: apps/api/tests/test_v13_mas.py, artifacts/quality-audit/e2e_results_v13.json, e2e_results_v14.json, screenshots/v13/, screenshots/v14/, scripts/fix_notifications.py, scripts/import_wazuh_sample.py, scripts/verify_v13_header.py (plus unrelated scripts/darwin_demo_api_key_finder.py, repair_back_end_task.ps1, tasks/, verify_backend_task_rolling.py included by git add -A per instruction).
- MAS live still BLOCKED: ANTHROPIC_API_KEY absent. User must add it to root .env and restart backend.

## v15 — Phase B (honest pages, no fake data)
- DB (absolute): C:\Users\Anton\SentinelX-AI\sentinelx_dev.db — counts unchanged: security_events 178, incidents 2, notifications 6, users 3, test_alert 0; response_actions 15 (0 pending), automation_runs 17, agent_runs 25, attack_techniques 5.
- Secret audit: scripts/darwin_demo_api_key_finder.py is clean — it only checks if ANTHROPIC_API_KEY is set and prints its length, never the value. Kept in repo.
- aiohttp: added to apps/api/requirements.txt (scripts/import_wazuh_sample.py needs it at import time).
- Attack Timeline: now GET /api/v1/incidents/{id}/timeline (incident picker + real events + MITRE techniques from attack_techniques). Incident 615B1F3B returns 43 items (13 events, first "SSH authentication failed" rule 5710 from 203.0.113.50) + 4 techniques (T1110 Credential Access). No fake IP 185.199.110.72, no invented stages. Empty state: "No timeline data yet".
- Response Center: new GET /api/v1/response-actions (status/priority filters) + PATCH /{id}/approve|reject reusing the existing approval service. Real rows: 15 actions, 0 pending -> honest empty state "No pending response actions". No ACT-01/INC-1047.
- Automation Center: existing GET /automation/runs (17 real runs) + new GET /automation/status {configured, reason}. On this machine N8N_WEBHOOK_BASE_URL is set, so configured=true; in tests with the env unset it returns configured=false. No 1420/85/310, no "2 min ago".
- Agents & Infrastructure: new GET /api/v1/agents/status returns the 5 real agents from ai/agents/__init__.py (log_analyst, correlation_agent, threat_hunter, incident_analyst, response_advisor — the registry has 5, not 6) with real last_status/duration_ms/run_count from agent_runs (all completed, 5 runs each). No CPU/RAM columns (psutil not installed, not faked). Empty -> "No agent runs recorded yet"; never-run -> last_status null shown as "Never run".
- Settings: removed the Send test alert button + severity dropdown from the Notifications tab (backend POST /notifications/test-alert kept for tests). Fixed the one raw Arabic description (descAr was rendered directly) -> all four preference descriptions now use L(ar, en). EN mode shows no Arabic in Settings.
- en.js: removed 5 fake dictionary entries (185.199.110.72, INC-1047) so they cannot leak into any page.
- Tests: new apps/api/tests/test_v15_honest_pages.py (5 tests: timeline 13 events, response list+approve, automation status false when unset, automation runs real, agents status 5 rows). Full suite from repo root: 174 passed (169 before + 5 new). Note: test_v13_mas.py::test_settings_reads_apps_api_env fails when run from apps/api/ (it writes to apps/api/.env relative to cwd) — pre-existing on b7a9b7b, passes from repo root. Ruff F401,F841,E9 exit 0. npx tsc --noEmit exit 0. npm run build exit 0; built dist contains no 185.199.110.72 and no ACT-01.
- Playwright (Chrome, 5173, EN): all 12 pages, no 404/500 text, no banned strings on the 4 fixed pages, Settings Notifications tab has no test-alert button and no Arabic. Screenshots: artifacts/quality-audit/screenshots/v15/ (attack-timeline-real.png, response-center-real.png, automation-center-real.png, agents-infrastructure-real.png, settings-notifications-en.png). JSON: artifacts/quality-audit/e2e_results_v15.json.
- EPS is still a 60-second snapshot (0.0 expected when idle). MAS still blocked: ANTHROPIC_API_KEY missing -> /mas/status configured=false. AI Investigation deterministic fallback text unchanged and honest.
- Backend restarted on 127.0.0.1:8000 with absolute root DATABASE_URL (PID 12512); Vite on 5173. No push.

## v16 — Logo once + EPS tooltip + Automation error details
- HEAD before: `dc10327` on `develop`. No push. DB unchanged (`sentinelx_dev.db`, 17 automation_runs still all failed with `{"status_code": 404}`; no migration, no data edit).
- Logo: Header no longer renders BrandEmblem + `SentinelX-AI` on desktop. Sidebar keeps the single brand block. Header shows route-based `<h1 data-testid="header-page-title">` (AR/EN labels for 12 routes). Mobile (<768px): small BrandEmblem only in header, no brand text. Removed decorative `SentinelX AI` label in SOCOverview risk gauge. LoginPage unchanged.
- EPS: Header events/sec wrapped in CSS hover/focus tooltip (`data-testid="header-event-rate-tooltip"`, role=tooltip). EPS=0 text: "No events in the last 60 seconds. Last event: <locale ts> (<relative>). To get live EPS, stream events from a Wazuh manager."; EPS>0: "Count of events received in the last 60 seconds, divided by 60." Backend `last_event_at` already existed (no API change).
- Automation (no DB migration): `AutomationRunOut` adds derived `error_message` + `response_status` computed from `response_payload` (only for `status == "failed"`); `/automation/status` adds `recent_runs_total`, `recent_runs_failed`, `recent_runs_succeeded`, `state` (`not_configured` / `configured_and_failing` / `configured_and_succeeding` / `configured_no_runs`) and keeps `configured` + `reason`. Live state: `configured_and_failing` (17/17 failed, HTTP 404 — `.env` has placeholder URL `https://your-instance.app.n8n.cloud/webhook`).
- UI: AutomationCenter banner by state; failed runs show `HTTP <status>` badge and error_message (140-char truncate + Show more).
- Tests: new `apps/api/tests/test_v16_header_automation.py` (3). Full suite from repo root: 177 passed (174 before + 3). Ruff F401,F841,E9 exit 0. `npx tsc --noEmit` exit 0; `npm run build` exit 0; banned-strings grep on dist 0/12.
- Backend restarted on 8000 (root DB) only; Vite 5173 left running. Playwright Chrome: brand count 1 (sidebar) / 0 header at 1280x800; all 12 page titles correct; tooltip hidden before hover + visible on hover with "last 60 seconds"; banner `configured_and_failing`; HTTP 404 + error_message visible; mobile header emblem visible with no brand text; 12 routes no 404/500. Screenshots `screenshots/v16/` (logo-once-page-title.png, eps-tooltip.png, automation-error-details.png, mobile-header-emblem.png). JSON `e2e_results_v16.json`.
- MAS still blocked (no `ANTHROPIC_API_KEY`). EPS still a 60s snapshot (0.0 when idle). No fake data. No existing test edited.

## v17 — Sidebar toggle once + search enhancement (on top of v16)
- HEAD before: `ed312c0`. No push. DB unchanged (no migration, no data edit).
- Toggle: removed the desktop collapse button from `Header.tsx`; Sidebar header button now `data-testid="sidebar-toggle"` (canonical, the only one). Header keeps only `data-testid="mobile-sidebar-toggle"` hamburger visible `md:hidden` (<768px) to open the drawer. Header props `onToggleSidebar`/`sidebarCollapsed` removed from Layout.
- EPS tooltip: unchanged from v16 (CSS hover/focus, `header-event-rate-tooltip`); re-verified on hover.
- Automation: unchanged from v16 derived fields + 4-state banner; re-verified live (`configured_and_failing`, 17 runs with HTTP 404 badge + error message).
- Search backend (`search_service.py` + `schemas/search.py`): events also match `external_event_id`; `SearchResultItem` adds `link` (=url), `severity`, `status`, `timestamp`; `SearchTechniqueHit` adds `incident_id`. URLs are now direct frontend deep links: incident `/incident-center?incident=<id>`, event `/live-events?event=<id>`, investigation `/investigation-room?investigation=<id>`, technique `/attack-timeline?technique=<tid>&incident=<incident_id>`. Old response keys kept. Empty/whitespace query returns 200 `{query:"", total:0, results:[]}`. Auth required, rate limit 60/60s/user (unchanged).
- Search frontend (`Header.tsx`): debounce 250ms + AbortController; grouped dropdown (Incidents/Events/Investigations/Techniques/Reports, empty groups hidden); highlight matches with `<mark>`; loading, error, `No results for "<q>"` empty state; keyboard ↑/↓/Enter/Esc; test ids `global-search-input`, `global-search-results`, `global-search-item`, `global-search-empty`, `global-search-group-*`. Note: no persisted reports entity exists, so no `report` hits today; group renders only if a report type is returned.
- Deep links: `IncidentCenter` (?incident), `LiveEvents` (?event), `InvestigationRoom` (?investigation) already read params. `AttackTimeline` now reads `?incident` + `?technique`, selects that incident, shows a filter note and highlights the matching technique chip (`data-matched="true"`).
- Tests: new `apps/api/tests/test_v17_search.py` (4). Full suite from repo root: 181 passed (177 before + 4). No existing test edited. Ruff F401,F841,E9 exit 0. `npx tsc --noEmit` exit 0; `npm run build` exit 0; banned-strings grep on dist 0/12.
- Backend restarted on 8000 (root DB) only; Vite 5173 left running. Playwright Chrome: toggle count 1 in sidebar / 0 in header at 1280x800; brand count 1; title "SOC Overview"; mobile emblem visible, no header brand text, mobile menu toggle visible, sidebar toggle hidden; EPS tooltip visible on hover with "last 60 seconds"; automation banner configured_and_failing with reason + 17 HTTP 404 badges/errors; search: "ssh" -> 10 items in Incidents+Events groups, 8 highlight marks, ArrowDown+Enter navigates to /incident-center?incident=..., works from /settings, "T1110" -> 5 technique hits -> /attack-timeline?technique=T1110&incident=..., filter visible + matched chip, "203.0.113.50" -> incident+event, "zzzzzz" -> `No results for "zzzzzz"`; 11 regression routes no 404/500; mas configured=false. Screenshots `screenshots/v17/` (sidebar-toggle-once.png, header-tooltip-events-sec.png, search-dropdown-ssh.png, search-empty-state.png, automation-error-details.png). JSON `e2e_results_v17.json`.
- MAS still blocked (no `ANTHROPIC_API_KEY`). EPS still a 60s snapshot. No fake data.

## v18 — DeepSeek-style sidebar toggle swap + cleanup of v16/v17 leftovers
- HEAD before: `3bdda62`. No push. No backend code change this turn; backend 8000 left running (health 200), Vite 5173 left running (200).
- Cleanup (behavior identical): removed unused `ChevronLeft` + `X` imports and dead mobile X close button from Sidebar (the swap toggle now closes the drawer); removed unused `t` from Sidebar, unused `lang` from AttackTimeline, unused `History` import from Header.
- Toggle swap (`Layout.tsx`, `Sidebar.jsx`, `Header.tsx`): `isMobile` via `matchMedia('(max-width: 767px)')`. Sidebar header renders `data-testid="sidebar-toggle"` (PanelLeftClose, "Collapse sidebar") only when expanded (desktop) or drawer open (mobile). Header renders the same testid (PanelLeftOpen, "Expand sidebar") only when desktop collapsed or mobile drawer closed; it sits before the page title. Layout passes `collapsed`, `isMobile`, `onToggleSidebar` to Header and `isMobile` to Sidebar. Main content margin transition 200ms (`md:ms-0` / `md:ms-64`); collapsed state still persisted in `sentinelx-sidebar-collapsed` via the synchronous `useState` initializer (applied before first paint).
- Static `data-testid="sidebar-toggle"` occurrences: 1 in Sidebar.jsx + 1 in Header.jsx; rendered count is always 1.
- Verify: `npx tsc --noEmit` exit 0; `npm run build` exit 0; banned-strings grep on dist 0/12; pytest 181 passed; ruff F401,F841,E9 exit 0.
- Playwright Chrome: expanded -> toggle count 1 in sidebar, header 0, brand once, main width 1024; collapse -> toggle count 1 in header before title, sidebar hidden, main width 1280; reopen -> back to 1024; reload keeps collapsed (`stored=1`) and expanded (`stored=0`); titles match state ("Collapse sidebar" / "Expand sidebar"); mobile 375x667: closed -> toggle in header, open -> toggle in drawer, drawer toggle closes, backdrop closes. Screenshots `screenshots/v18/` (sidebar-expanded-toggle-inside.png, sidebar-collapsed-toggle-in-header.png, sidebar-reopened.png, mobile-drawer-open.png). JSON `e2e_results_v18.json`.
- No existing test edited; MAS still blocked; EPS snapshot; no fake data.

## v19 — MAS live provider (mwapi) + output normalization + test isolation
- Provider configured in root `.env` (gitignored, not committed): `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL=https://api.mwapi.dev/v1`, `ANTHROPIC_MODEL=claude-sonnet-4-6`. Default model `claude-sonnet-4-5` is not served by this account (404); `claude-sonnet-4-6` is in the provider model list. Backend restarted on 8000 (root DB); `/mas/status` -> configured=true, provider=mwapi, live=true.
- Live run verified: `POST /api/v1/mas/analyze` on open incident 615b1f3b -> 200, status completed, verdict likely_compromise, severity high, all 4 agents returned. `/mas/models` returns the provider list.
- Robustness: `ai/mas/schemas.py` normalizes case/space/synonym variants for verdict, severity, risk_rating, action priority and technique_id before strict validation (unknown values still rejected). `ai/mas/pipeline.py` system prompt now lists allowed enum values for lead and offensive agents.
- Tests: new `apps/api/tests/test_v18_mas_output_normalize.py` (3). `apps/api/tests/conftest.py` autouse fixture isolates Anthropic settings (key=None, base_url=anthropic.com) so tests never call a live provider when the local .env has a key. API 184 passed (181 + 3), AI 298 passed, ruff F401,F841,E9 exit 0. No existing test assertion changed.
- Secrets: key is only in root `.env`, never printed, never committed. No push.

## v20 — MAS cleanup, live distinct prompts, auto-notification
- v20: deleted 2 failed mas_runs (pre-provider-config history: `claude-sonnet-4-5` HTTP 404 and lead verdict schema failure) plus 2 failed runs from v20 live attempts (provider quota 429 and missing offensive summary field); 4 completed runs preserved.
- v20: `MasService.run` adds a `Notification` (type `mas_likely_compromise`, resource_type `mas_run`) for the run owner in the same commit when verdict contains `compromise` or severity is `high`/`critical`; `NotificationOut` adds derived `link` (`/mas?run=<id>`); bell dropdown navigates via `link` and shows relative time; `/mas?run=<id>` opens that run. New tests `apps/api/tests/test_v20_mas_notification.py` (2).
- v20 verification: API tests 186 passed (184 + 2), ruff F401,F841,E9 exit 0, `npx tsc --noEmit` exit 0, `npm run build` exit 0. Live prompts P1/P2 both 200 and distinct (`artifacts/quality-audit/mas_live_v20/`): P1 verdict suspicious/high, P2 likely_compromise/high. Playwright Chrome (e2e_results_v20.json, screenshots/v20/): bell badge 2, dropdown shows `MAS verdict: likely_compromise (high)` with body excerpt + `2 hours ago`, click opens `/mas?run=b0b84f1e-...` with result, badge drops to 1. Provider quota then returned HTTP 429 (`额度已用完`), so the UI-driven new run step could not complete live; notification flow was verified against the completed live runs. `.env` ignored via `.gitignore:2`; key matches in `3bdda62..HEAD` = 0. AI Investigation still deterministic fallback (BLOCKED, not changed this turn): `log_analyst` in `agent_runs` has reason `Deterministic fallback (no LLM configured)`, same text visible on `/investigation-room`.

## v25 Phase 6
- 5 investigation agents upgraded to LLM-backed (AnthropicClient): ai/agents/llm_backed.py
- ENABLE_DEV_FALLBACK added to config.py + .env.example
- Typed errors: LLMTimeoutError, LLMRateLimitedError, LLMUnavailableError, LLMInvalidOutputError
- 7 new tests in apps/api/tests/test_v25_investigation_llm.py
- pytest 193 passed, ruff exit 0, validate_repo 0, contracts_lock 0, tsc 0, build 0
- Commit d5c68b0; ahead=31 (not pushed)
- Live verification BLOCKED (provider quota exhausted)

## v25 — Final status (cleanup v26)
- Commit: 9a49b45
- Tests: 193 passed (186 + 7 new v25)
- ruff F401,F841,E9: exit 0
- validate_repo.py: exit 0
- contracts_lock.py: exit 0
- tsc --noEmit: exit 0
- npm run build: exit 0
- Phase 6 (5 investigation agents LLM-backed): COMPLETE
  - ai/agents/llm_backed.py — reuses AnthropicClient,
    <untrusted_telemetry>, grounding, repair retry
  - ENABLE_DEV_FALLBACK flag in config.py + .env.example
  - 503 LLM_NOT_CONFIGURED when missing + flag=false
  - typed errors: 504/503/502
  - 7 tests in apps/api/tests/test_v25_investigation_llm.py
- 12/12 pages: real DB data or honest empty states
- Sidebar: DeepSeek-style swap toggle (v18)
- EPS tooltip, Automation Center error details, search enhancement: all live (v16/v17)
- Banned strings in dist: 0/12
- Ahead of fork/develop: 31 (push pending — see BLOCKED)
- BLOCKED (user actions needed):
  1) revoke/rotate sk-fa76... on mwapi.dev
  2) top up quota or switch provider
  3) push to fork (use GitHub Desktop or SSH)
  4) live verification (needs 1+2)

## v10 Phase 7 ? Frontend wiring (B1?B9, B11) ? GREEN
- Commit `6ae8e2c` (amended earlier): removed Globe icon from LanguageToggle; removed duplicate Header user badge; single PanelLeft sidebar toggle with localStorage persistence; custom `BrandEmblem` SVG; live debounced global search (keyboard nav + deep links); live notifications bell popover + `/notifications` page; Settings tabs wired to profile/security/notifications/RBAC/audit APIs; live telemetry posture/EPS in Header; `/mas` page with status + 4-agent list + run history; WCAG `--dim` token fixes (dark 140 155 175, light 71 85 105); routes `/mas`, `/notifications`; query-param handling in IncidentCenter/LiveEvents/InvestigationRoom.
- `npx tsc --noEmit` exit 0; `npm run build` exit 0.

## v10 Phase 8 ? E2E verification & closeout ? GREEN
- Isolation: verification API on `127.0.0.1:8123` (PID 3500) with synthetic temp DB `C:/Users/Anton/AppData/Local/Temp/opencode/sentinelx_v10_verify.db`; Vite web on `127.0.0.1:5273` (PID 2600) proxying `/api` to 8123; visible Chrome PID 18860 launched at `http://127.0.0.1:5273/login`. Port 8000 (PID 17024) and port 5173 were not touched; `apps/api/sentinelx_dev.db` was not recreated/modified.
- Product fix: `apps/api/app/services/investigation_service.py` now selects the five LLM-backed agents by default when `INVESTIGATION_AGENT_REGISTRY` is empty and `llm_configured(settings)` is true (explicit factory still wins; unconfigured envs stay baseline). Tracked `test_v25_investigation_llm.py` 7/7 passed.
- Lint: `ruff check apps/api/app ai` ? All checks passed (import cleanups in `assistant.py`, `production_agent_registry.py`, `mas_service.py`, `llm_backed.py`).
- Tests: `.\.venv\Scripts\python.exe -m pytest apps/api/tests ai/tests -q --ignore=apps/api/tests/test_v27_llm_fallback_flag.py` -> 491 passed, 0 failed in 128.29s. Baseline at Phase 0: 423 passed.
- Untracked user WIP `apps/api/tests/test_v27_llm_fallback_flag.py`: run separately -> 10 passed, 2 failed. Both failures are defects in the test itself (`with pytest.raises(...): pass` executes nothing; `pytest.asyncio.run` does not exist). File left untouched, not committed. `ai/agents/llm_backed.py` also carries local uncommitted fallback-flag WIP; left as-is/preserved.
- Frontend: `npx tsc --noEmit` exit 0; `npm run build` exit 0 (dist JS 510.85 kB / gzip 146.83 kB, CSS 40.74 kB / gzip 8.08 kB; chunk-size warning only).
- Playwright (global Python Playwright + installed system Chrome, no package install): desktop 1600x900 19/19 checks PASS; mobile 390x844 4/4 checks PASS (no horizontal overflow, drawer open/Escape close). Evidence: `artifacts/quality-audit/e2e_results.json`, `PHASE8_VERIFICATION.md`, screenshots `01`?`12`.
- Live API checks on 8123: login admin@sentinelx.local OK; `/api/v1/health` 200; telemetry posture=secure eps=0.0; notifications 0/0; MAS status configured=true live=true provider=mwapi model=claude-sonnet-4-6 base_url=https://api.mwapi.dev; search `q=ssh` returns 200 empty on synthetic DB.
- WCAG contrast after fix: dark canvas 6.99, surface 6.43, surface-alt 6.64; light canvas 6.92, surface 7.58, surface-alt 7.24 (all >= 4.5:1 AA).
- Remaining BLOCKED: F-11 pytest upgrade (approval/install needed); live MAS analyze (root `.env` still contains old `sk-fa76` key; key value not printed; user must replace key/base URL/model and restart 8000); DOCX visual render (no soffice/libreoffice).

## Post-approval closeout (2026-12-16, after user approved BLOCKED items)
- F-11 RESOLVED: installed `pytest==9.2.0` and `pytest-asyncio==1.5.0` into `.venv`; updated `apps/api/requirements.txt` pins to `pytest>=9.2.0,<10.0.0` and `pytest-asyncio>=1.5.0,<2.0.0`. Full suite: **503 passed, 0 failed, 0 skipped in 125.26s** (was 491 passed + 12 WIP tests fixed). `ruff check apps/api/app ai apps/api/tests/test_v27_llm_fallback_flag.py`: all checks passed.
- WIP test RESOLVED: `apps/api/tests/test_v27_llm_fallback_flag.py` rewritten to actually exercise `LLMAgent` fallback flag paths (12 async tests, all pass; no stubs; uses `AnthropicTransportError`, `AnthropicHTTPError(429/503)`, invalid JSON, schema mismatch, repair retry count). Not shipped/weakened: assertions cover both flag=false raises typed errors and flag=true returns deterministic marker; now tracked and committed.
- MAS live still BLOCKED: root `.env` still contains old key marker `sk-fa76` (count=1; value never printed); no new key was supplied. User must replace `ANTHROPIC_API_KEY`/`LLM_API_KEY`/base URL/model and restart 8000.
- DOCX visual still BLOCKED: no Microsoft Word, LibreOffice, WPS, OnlyOffice, or pandoc found on this machine; XML structural tests remain green.
- Push: pushed local `develop` (35 commits, `6311720..696fc54`) to `fork` (`drantonhanna2005-beep/SentinelX-AI`) over HTTPS in 7 incremental fast-forward pushes (the single 13MB push hit HTTP 408); verified `git ls-remote fork refs/heads/develop` = local HEAD. No force-push; `origin` not pushed.
