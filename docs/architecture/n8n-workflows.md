# Deliverable 9: n8n Workflow Specifications

**Location:** `automation/workflows/`  
**Full Implementation & Setup Guide:** [`automation/README.md`](../../automation/README.md)  
**Target Platform:** n8n Cloud  
**Security:** All webhooks verify `X-N8N-Signature` (HMAC-SHA256), `X-SentinelX-Webhook-Key`, or `Authorization: Bearer` secret, enforce payload schema validation, check `idempotency_key` against `automation_runs`, and report execution results back via `POST /api/v1/automation/callback`.

---

## 1. Workflow A — Incident Triage (`workflow_a_triage.json`)

- **Trigger:** Outbound webhook from FastAPI (`workflow_a_triage`) when a new incident is created or escalates to `high`/`critical`.
- **Flow:**
  1. `Webhook` → Authenticate signature/secret & validate required fields (`incident_id`, `severity`, `idempotency_key`).
  2. `GET /api/v1/automation/runs?idempotency_key=...` → Prevent duplicate execution.
  3. `GET /api/v1/incidents/{incident_id}` (plus `GET /api/v1/investigations/{latest_investigation_id}` when available) → Verify authoritative state.
  4. `IF` (`severity` in `["high", "critical"]`) → Search existing GitHub Issue for `incident_id`; create structured GitHub Issue if none exists.
  5. `Send SOC Notification` (Slack/Discord configurable webhook via `SOC_NOTIFICATION_WEBHOOK_URL`).
  6. `POST /api/v1/automation/callback` → Update `automation_runs` status (`succeeded` / `failed`) and `external_reference`.

---

## 2. Workflow B — Human Approval (`workflow_b_approval.json`)

- **Trigger:** Outbound webhook from FastAPI (`workflow_b_approval`) after `POST /api/v1/incidents/{incident_id}/approvals` records an `approved` decision.
- **Flow:**
  1. `Approval Webhook` → Authenticate signature/secret & validate `incident_id`, `decision`, `approved_by`, `idempotency_key`.
  2. `Validate Decision` → Confirm `decision == "approved"`, check idempotency, and verify backend state via `GET /api/v1/incidents/{incident_id}` and `GET /api/v1/investigations/{latest_investigation_id}`.
  3. `Create / Update Response Ticket` → Post approved action plan on the existing incident GitHub Issue or create a new GitHub response ticket if none exists.
  4. `Send SOC Notification` with ticket reference.
  5. `POST /api/v1/automation/callback` → Save `succeeded` / `failed` status and `external_reference` in `automation_runs`.
- **Safety Constraint:** No unrestricted shell execution or autonomous destructive host/firewall commands.

---

## 3. Workflow C — Incident Lifecycle (`workflow_c_lifecycle.json`)

- **Trigger:** Outbound webhook from FastAPI (`workflow_c_lifecycle`) when incident status transitions to `contained` (`POST /incidents/{id}/contain`) or `closed` (`POST /incidents/{id}/close`).
- **Flow:**
  1. `Status Change Webhook` → Authenticate & validate payload (`incident_id`, `status`, `idempotency_key`).
  2. `Check Idempotency & Fetch Incident` → `GET /api/v1/incidents/{incident_id}` + `GET /api/v1/automation/runs?incident_id=...`.
  3. `Update GitHub Issue` → Add lifecycle/resolution comment; close the GitHub Issue **only** when `status == "closed"`, or label `status:contained` while keeping it open for `contained`.
  4. `Send SOC Notification` → Post lifecycle update.
  5. `POST /api/v1/automation/callback` → Record execution result in `automation_runs`.
