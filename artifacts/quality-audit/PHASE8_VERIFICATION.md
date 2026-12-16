# Phase 8 — E2E Verification & Final Evidence (v10 closeout)

Date: 2026-12-16
Branch: `develop` (local commits only, no push)
Base at Phase 8 start: `74c3421` (includes v10 phases 0–7 commits and subsequent v12–v27 work).

## Running verification instances (isolated from port 8000/5173)

| Service | URL | PID | Notes |
|---|---|---|---|
| API (synthetic verification DB) | `http://127.0.0.1:8123` | 3500 | `DATABASE_URL=sqlite+aiosqlite:///C:/Users/Anton/AppData/Local/Temp/opencode/sentinelx_v10_verify.db` (synthetic, clearly labeled temp file; not `sentinelx_dev.db`) |
| Web (Vite dev) | `http://127.0.0.1:5273` | 2600 | Proxy `/api` → `127.0.0.1:8123` via `API_PROXY_TARGET` |
| Visible Chrome | `http://127.0.0.1:5273/login` | 18860 | Launched with isolated temp profile; login page visible |

Pre-existing port 8000 / port 5173 listeners were not stopped or modified by this verification.

Dev fixture credentials (seeded by `apps/api/app/core/seed.py`, development only): `admin@sentinelx.local` / repository demo password in `seed.py`.

## Test results

- Command: `.\.venv\Scripts\python.exe -m pytest apps/api/tests ai/tests -q --ignore=apps/api/tests/test_v27_llm_fallback_flag.py`
- Result: **491 passed in 128.29s** (0 failed, 0 skipped). Baseline at Phase 0 was 423 passed.
- `ruff check apps/api/app ai`: **All checks passed** (exit 0).
- `ruff check apps/api ai` full scope: 11 findings, all in test files (6 pre-existing tracked test files + the untracked WIP file below); test files were not edited to make them pass.
- Untracked user WIP file `apps/api/tests/test_v27_llm_fallback_flag.py`: run separately → **10 passed, 2 failed**. Both failures are test-code defects (`with pytest.raises(...): pass` never calls code; `pytest.asyncio.run(...)` does not exist). File was left untouched and is not committed.

## Code fix made during Phase 8

- `apps/api/app/services/investigation_service.py`: when `INVESTIGATION_AGENT_REGISTRY` is empty and Anthropic is configured (`llm_configured(settings)`), the five LLM-backed investigation agents are used by default instead of the baseline evidence-only path. This made the tracked `test_v25_investigation_llm.py` suite pass (7/7). An explicit factory still wins; unconfigured environments remain on baseline.
- Ruff-only import cleanup in `apps/api/app/api/v1/assistant.py`, `apps/api/app/integrations/production_agent_registry.py`, `apps/api/app/services/mas_service.py`, `ai/agents/llm_backed.py` (the latter also holds previously uncommitted local fallback-flag work, committed together).

## Frontend verification

- `npx tsc --noEmit`: exit 0.
- `npm run build`: exit 0 (14.65s; `dist/assets/index-BahgU9K4.js` 510.85 kB / gzip 146.83 kB; CSS 40.74 kB / gzip 8.08 kB; Vite chunk-size warning only).
- Playwright E2E (globally installed Python Playwright + installed system Chrome, no packages downloaded):
  - Desktop (1600×900): **19/19 checks passed** — login redirect, brand emblem, live telemetry posture/event-rate, sidebar collapse + localStorage persistence, global search dropdown, notifications popover/page, Settings profile/security/notification tabs, MAS page with four agents, theme toggle, `--dim` token.
  - Mobile (390×844): **4/4 checks passed** — no horizontal overflow, mobile toggle visible, drawer opens (`is-mobile-open`), Escape closes drawer.
  - Console: one generic `Failed to load resource: 404` message (not tied to any failed API response in network tracing; no page errors). All traced API calls returned < 400.
- Evidence JSON: `artifacts/quality-audit/e2e_results.json` (includes desktop + mobile).
- Screenshots (this verification): `01-login.png`, `02-soc-overview.png`, `03-global-search.png`, `04-notifications-popover.png`, `05-notifications-page.png`, `06-settings-profile.png`, `07-settings-security.png`, `08-settings-notifications.png`, `09-mas.png`, `10-light-mode.png`, `11-mobile-soc-overview.png`, `12-mobile-sidebar.png` under `artifacts/quality-audit/screenshots/`.

## WCAG contrast (B11)

Token values changed to `--dim: 140 155 175` (dark) and `--dim: 71 85 105` (light).

| Theme | Background | Before | After |
|---|---|---|---|
| Dark | canvas `5 11 15` | 4.16 | 6.99 |
| Dark | surface `11 23 29` | 3.82 | 6.43 |
| Dark | surface-alt `8 19 26` | 3.95 | 6.64 |
| Light | canvas `241 245 249` | 4.34 | 6.92 |
| Light | surface `255 255 255` | 4.76 | 7.58 |
| Light | surface-alt `248 250 252` | 4.55 | 7.24 |

All adjusted `--dim` combinations are >= 4.5:1 AA; other tested tokens were already >= 4.5.

## MAS status / live check

- `GET /api/v1/mas/status` (8123): `configured=true`, `live=true`, `provider=mwapi`, `model=claude-sonnet-4-6`, `version=2023-06-01`, `max_tokens=2048`, `base_url=https://api.mwapi.dev`, `error=null`.
- Root `.env` still contains the old key (`Select-String` count = 1; value not printed). The user-provided new key is not available to this session, so live `POST /api/v1/mas/analyze` remains **BLOCKED** until `.env` is updated by the user and the 8000 backend is restarted. Old-key calls have returned 502 quota errors.
- No fallback/canned MAS output exists; mocked pipeline/API tests pass (7 tests in `test_v10_phase6_mas.py`).

## Notes on `/health` 404 and missing investigation list

- Repeated `GET /health` 404 is not emitted by SentinelX; the app health endpoint is `GET /api/v1/health` (200). It comes from an external check/tool.
- `GET /api/v1/investigations` 404 is by design (no list endpoint); detail `GET /api/v1/investigations/{id}` is 200.

## Final matrix (v10)

| Item | Status | Evidence |
|---|---|---|
| F-05 logout + sessions + jti | PASS | Phase 2 tests; `/auth/logout`, `user_sessions`; Settings sessions tab E2E |
| F-06 rate limits (global + login + search) | PASS | Phase 2/4 tests |
| F-07 SSE resume/partial | PASS | Phase 2 tests (`Last-Event-ID`, `retry`, `partial`) |
| F-08 trusted proxy IP | PASS | Phase 1 `test_v10_security.py` |
| F-09 prod docs off | PASS | Phase 1 tests |
| F-10 security headers | PASS | Phase 1 tests; API responses include CSP/Permissions-Policy/no-store |
| F-11 pytest upgrade | **BLOCKED** | Needs approval to install `pytest==9.2.0 pytest-asyncio==1.5.0` and bump requirements; currently 8.4.2/0.26.0 |
| Report defects (b)–(g) | PASS | Phase 3 `test_v10_phase3_reports.py` (4); 15 sections A–O, sanitization, MITRE headers, compromise escalation |
| Reports XSS/HTML/DOCX sanitization | PASS | Phase 3 tests (structural DOCX/PDF XML); visual DOCX render BLOCKED (no soffice/libreoffice) |
| Notifications / Search / Telemetry API + UI | PASS | Phase 4 tests; E2E desktop checks |
| Settings endpoints + UI (profile, password, sessions, tokens, users/RBAC, export, audit) | PASS | Phase 5 tests; E2E tabs; admin RBAC |
| Anthropic 4-agent MAS (mocked) | PASS | Phase 6 tests (7) |
| MAS live analyze | **BLOCKED** | `.env` still old key; update key + restart required (no new key available) |
| Header/Sidebar/Brand B1–B4 | PASS | E2E; emblem SVG on Sidebar/Header/Login; single sidebar toggle; collapse persisted |
| Search B5 | PASS (UI open; backend API tests) | Search dropdown opened in E2E; backend `test_v17_search.py` + Phase 4 tests; empty synthetic DB yields empty state |
| Notifications B6 | PASS | Bell numeric badge, popover, read/read-all, notifications page E2E |
| Settings B7 | PASS | Profile/security/notifications tabs E2E; admin endpoints tested |
| Telemetry B8 | PASS | Header posture/event rate from `/telemetry/status` (0.0/sec on idle synthetic DB) |
| MAS UI B9 | PASS | `/mas` page renders status + 4 agents; run history empty state |
| Build B10 | PASS | `tsc --noEmit` 0; `npm run build` 0 |
| Dark/Light + WCAG B11 | PASS | Token ratios table above; theme toggle E2E |
| Mobile responsive | PASS | 4/4 mobile checks; screenshots 11–12 |
| Visible browser | PASS | Chrome PID 18860 launched at `http://127.0.0.1:5273/login` |
| Automated tests | PASS | 491 tracked passed; untracked WIP test 10/2 documented |
| No existing test edited | PASS | `git diff` touches no tracked test file |
| No secrets printed/committed | PASS | No key values in logs/artifacts/commits; `.env` old key value not printed |
| Ports 8000/14908 & `sentinelx_dev.db` untouched | PASS | Verification used 8123/5273 and temp synthetic DB only |
| Commits local, no push | PASS | `git log origin/develop..develop` ahead locally; no push run |
