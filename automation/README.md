# SentinelX AI — n8n Cloud Automation Guide

**Owner:** Team 3 (Delta) — Automation  
**Target Platform:** n8n Cloud  
**Workflow Exports:** `automation/workflows/`  
**Environment Template:** [`automation/.env.example`](.env.example)

---

## 1. Overview & Safety Principles

SentinelX AI delegates incident triage ticketing, human-approved response ticketing, and incident lifecycle synchronization to three n8n Cloud workflows:

1. **Workflow A — Incident Triage** ([`workflow_a_triage.json`](workflows/workflow_a_triage.json))
2. **Workflow B — Human Approval** ([`workflow_b_approval.json`](workflows/workflow_b_approval.json))
3. **Workflow C — Incident Lifecycle** ([`workflow_c_lifecycle.json`](workflows/workflow_c_lifecycle.json))

### Security & Safety Guarantees

- **Zero Autonomous Destructive Actions:** None of the workflows contain shell execution (`executeCommand`), SSH nodes, or automated firewall/host isolation calls.
- **Human-in-the-Loop Enforcement:** Workflow B verifies `decision == "approved"` both on the inbound webhook and against the authoritative FastAPI backend (`GET /api/v1/incidents/{incident_id}` and `GET /api/v1/investigations/{investigation_id}`) before creating a response ticket.
- **Fail-Closed Authentication:** Every webhook accepts `X-N8N-Signature` (HMAC-SHA256 over the request body), `X-SentinelX-Webhook-Key`, or `Authorization: Bearer <N8N_WEBHOOK_SECRET>`. Missing or invalid credentials return `401 Unauthorized`.
- **Idempotency & Duplicate Prevention:** Every workflow checks `idempotency_key` against `GET /api/v1/automation/runs?idempotency_key=...` and searches GitHub Issues by `incident_id` before creating any issue.
- **No Hardcoded Secrets:** All secrets live in n8n Cloud environment variables and encrypted n8n credentials (`githubApi`).

---

## 2. Workflow Specifications

### 2.1 Workflow A — Incident Triage (`workflow_a_triage.json`)

- **Purpose:** Automatically triage newly created or escalated `high` / `critical` security incidents by opening a structured GitHub Issue, notifying the SOC team, and recording the result in `automation_runs`.
- **Webhook Path:** `POST /webhook/workflow_a_triage`
- **Node Sequence:**
  1. `Triage Webhook` (`n8n-nodes-base.webhook`, `rawBody: true`, `responseMode: responseNode`)
  2. `Authenticate & Validate Triage` — verifies `X-N8N-Signature` / `X-SentinelX-Webhook-Key` / Bearer secret and validates UUID `incident_id`, `severity`, `idempotency_key`.
  3. `Auth & Schema Valid?` — returns `401` or `422` via `Respond Auth/Validation Error` on failure.
  4. `Resolve Backend Auth` → `Has Static API Token?` → `Backend Login` (`POST /api/v1/auth/login`) → `Extract Bearer Token`.
  5. `Check Idempotency Run` (`GET /api/v1/automation/runs?idempotency_key=...`) → `Evaluate Idempotency` → `Should Proceed (Not Duplicate)?` (returns `200 duplicate` if already completed).
  6. `Fetch Authoritative Incident` (`GET /api/v1/incidents/{incident_id}`) → `Verify Incident & Severity`.
  7. `High or Critical Severity?`:
     - If `low` or `medium` (or fetch failed): `Prepare Skip or Error Callback` → `Record Skip/Failure Callback` (`POST /api/v1/automation/callback`) → `Respond Skip or Failure` (`200` skipped with no GitHub Issue/SOC alert, or `404`/`502` failed).
     - If `high` or `critical`: `Has Investigation?` → optional `Fetch Investigation Details` (`GET /api/v1/investigations/{latest_investigation_id}`) → `Build GitHub Issue Context`.
  8. `Search Existing GitHub Issue` → `Check Existing Issue Result` → `GitHub Issue Already Exists?` → `Create GitHub Issue` (only if not found) → `Resolve GitHub Ticket Reference`.
  9. `Build SOC Notification` → `Notification Configured?` → `Send SOC Notification`.
  10. `Prepare Callback Payload` (signs JSON body with `X-N8N-Signature`) → `Record Automation Callback` (`POST /api/v1/automation/callback`) → `Build Final Webhook Response` → `Respond Final Result`.

### 2.2 Workflow B — Human Approval (`workflow_b_approval.json`)

- **Purpose:** Process human-approved incident response plans from FastAPI, create or update a GitHub response ticket containing the approved plan, notify the SOC team, and store `external_reference` in `automation_runs`.
- **Webhook Path:** `POST /webhook/workflow_b_approval`
- **Node Sequence:**
  1. `Approval Webhook` (`n8n-nodes-base.webhook`)
  2. `Authenticate & Validate Approval` — verifies webhook auth and validates `incident_id`, `idempotency_key`, `decision` (`approved` | `rejected`), and `approved_by`.
  3. `Auth, Schema & Approved?` — returns `401`/`422` on auth/schema errors or `200 skipped` if `decision != "approved"`.
  4. `Resolve Backend Auth` → `Backend Login` → `Extract Bearer Token`.
  5. `Check Idempotency Run` → `Evaluate Idempotency` → `Should Proceed (Not Duplicate)?`.
  6. `Fetch Authoritative Incident` (`GET /api/v1/incidents/{incident_id}`) → `Prepare Investigation Lookup` → `Verify Approval State via Investigation` (`GET /api/v1/investigations/{latest_investigation_id}`) → `Confirm Backend Approval & Build Ticket`.
  7. `Backend Approval Confirmed?` — if not confirmed, sends `failed` callback and responds `409`/`502`.
  8. `Search Existing GitHub Issue` → `Decide Ticket Action` → `Existing Incident Issue Found?`:
     - If found: `Comment Approved Plan on Issue` (posts the approved plan without creating a duplicate issue).
     - If not found: `Create Response Ticket Issue` (creates `[Response Plan][SEVERITY] ...` issue).
  9. `Resolve Response Ticket Reference` → `Build SOC Notification` → `Send SOC Notification`.
  10. `Prepare Callback Payload` → `Record Automation Callback` (`POST /api/v1/automation/callback` with `external_reference`) → `Build Final Webhook Response` → `Respond Final Result`.

### 2.3 Workflow C — Incident Lifecycle (`workflow_c_lifecycle.json`)

- **Purpose:** Synchronize incident lifecycle transitions (`contained`, `closed`) to the linked GitHub Issue and SOC notifications, closing the GitHub Issue **only** when status is `closed`.
- **Webhook Path:** `POST /webhook/workflow_c_lifecycle`
- **Node Sequence:**
  1. `Lifecycle Webhook` (`n8n-nodes-base.webhook`)
  2. `Authenticate & Validate Lifecycle` — verifies webhook auth and validates `incident_id`, `idempotency_key`, and `status` (`contained` | `closed`).
  3. `Auth & Schema Valid?` — returns `401`/`422` on failure.
  4. `Resolve Backend Auth` → `Backend Login` → `Extract Bearer Token`.
  5. `Check Idempotency Run` → `Evaluate Idempotency` → `Should Proceed (Not Duplicate)?`.
  6. `Fetch Authoritative Incident` (`GET /api/v1/incidents/{incident_id}`) + `Fetch Incident Automation Runs` (`GET /api/v1/automation/runs?incident_id=...`) → `Verify Lifecycle Transition`.
  7. `Valid Lifecycle State?` — if backend status is not `contained`/`closed`, sends `failed` callback and responds `409`.
  8. `Issue Number Already Known?` → optional `Search Related GitHub Issue` → `Resolve GitHub Issue Target`.
  9. `Related GitHub Issue Found?`:
     - If found: `Add Lifecycle Comment on Issue` → `Should Close Issue (Status Closed)?`:
       - `closed`: `Close GitHub Issue` (`PATCH .../issues/{number}` with `state: "closed"`).
       - `contained`: `Label Issue Contained` (`POST .../issues/{number}/labels` with `status:contained`; issue remains **open**).
     - Regardless of whether a GitHub issue existed, continues to `Summarize Lifecycle Execution`.
  10. `Build SOC Notification` → `Send SOC Notification` → `Prepare Callback Payload` → `Record Automation Callback` → `Build Final Webhook Response` → `Respond Final Result`.

---

## 3. Webhook Payloads & Backend API Endpoints

### 3.1 Required Outbound Webhook Payloads (FastAPI → n8n)

- **Workflow A (`POST /webhook/workflow_a_triage`):**
  ```json
  {
    "event": "incident.created",
    "incident_id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "Correlated Security Activity on linux-server-01 (4 events)",
    "summary": "Multiple SSH authentication failures followed by privilege escalation",
    "severity": "high",
    "risk_score": 78,
    "status": "open",
    "workflow_name": "workflow_a_triage",
    "response_action_id": null,
    "idempotency_key": "incident-created-550e8400-e29b-41d4-a716-446655440000",
    "external_reference": null
  }
  ```

- **Workflow B (`POST /webhook/workflow_b_approval`):**
  ```json
  {
    "event": "response_action.approved",
    "incident_id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "Correlated Security Activity on linux-server-01 (4 events)",
    "summary": "Multiple SSH authentication failures",
    "severity": "high",
    "risk_score": 78,
    "status": "pending_approval",
    "workflow_name": "workflow_b_approval",
    "response_action_id": "660e8400-e29b-41d4-a716-446655440001",
    "idempotency_key": "approval-660e8400-e29b-41d4-a716-446655440001",
    "decision": "approved",
    "approved_by": "00000000-0000-0000-0000-000000000001",
    "approved_at": "2026-12-08T12:00:00+00:00",
    "action_type": "block_source_ip",
    "action_priority": "high",
    "action_description": "Block offending source IP on perimeter firewall via change ticket",
    "operational_risk": "low",
    "approval_comment": "Verified brute-force telemetry"
  }
  ```

- **Workflow C (`POST /webhook/workflow_c_lifecycle`):**
  ```json
  {
    "event": "incident.closed",
    "incident_id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "Correlated Security Activity on linux-server-01 (4 events)",
    "summary": "Confirmed unauthorized attempts blocked.",
    "severity": "high",
    "risk_score": 78,
    "status": "closed",
    "workflow_name": "workflow_c_lifecycle",
    "response_action_id": null,
    "idempotency_key": "close-550e8400-e29b-41d4-a716-446655440000",
    "external_reference": "https://github.com/magic-mina1/SentinelX-AI/issues/42",
    "closed_at": "2026-12-08T12:30:00+00:00"
  }
  ```

### 3.2 Backend API Endpoints Used

| Endpoint | Auth | Purpose |
|---|---|---|
| `POST /api/v1/auth/login` | Public | Obtains short-lived JWT Bearer token for n8n service account |
| `GET /api/v1/incidents/{incident_id}` | JWT (`admin`, `analyst`, `viewer`) | Verifies authoritative incident severity, status, summary, events |
| `GET /api/v1/investigations/{investigation_id}` | JWT (`admin`, `analyst`, `viewer`) | Fetches evidence, MITRE ATT&CK techniques, and response approval state |
| `GET /api/v1/automation/runs` | JWT (`admin`, `analyst`, `viewer`) | Checks `idempotency_key` duplicates and finds prior `external_reference` |
| `POST /api/v1/automation/trigger` | JWT (`admin`, `analyst`) | Manually/programmatically triggers Workflows A, B, or C |
| `POST /api/v1/automation/callback` | `X-N8N-Signature` / `X-SentinelX-Webhook-Key` / Bearer | Records workflow `status` (`running`/`succeeded`/`failed`) & `external_reference` in `automation_runs` |
| `POST /api/v1/incidents/{incident_id}/approvals` | JWT (`admin`, `analyst`) | Records approval decision and triggers Workflow B if `approved` |
| `POST /api/v1/incidents/{incident_id}/contain` | JWT (`admin`, `analyst`) | Sets incident status to `contained` and triggers Workflow C |
| `POST /api/v1/incidents/{incident_id}/close` | JWT (`admin`, `analyst`) | Sets incident status to `closed` and triggers Workflow C |

---

## 4. Credentials & Environment Setup

### 4.1 FastAPI Backend Environment (`.env` / Render)

```env
N8N_WEBHOOK_BASE_URL=https://your-instance.app.n8n.cloud/webhook
N8N_WEBHOOK_SECRET=replace-with-32-plus-char-random-secret
N8N_TIMEOUT_SECONDS=15
```

Create a dedicated n8n service user in FastAPI:
```bash
cd apps/api
python -m app.create_user --email n8n-automation@sentinelx.example.com --name "n8n Automation" --role analyst
```

### 4.2 n8n Cloud Environment Variables

Set every variable from [`automation/.env.example`](.env.example) in **n8n Cloud → Settings → Variables** (or Environment Variables on self-hosted n8n).

### 4.3 GitHub Credentials Setup

1. In n8n Cloud, go to **Credentials → Add Credential → GitHub API (`githubApi`)**.
2. Name the credential `GitHub SentinelX Account`.
3. Provide a fine-grained GitHub Personal Access Token (PAT) scoped ONLY to the target repository (`magic-mina1/SentinelX-AI`) with **Issues: Read and write** permission.
4. After importing each workflow JSON, open all GitHub HTTP Request nodes (`Search Existing GitHub Issue`, `Create GitHub Issue`, `Comment Approved Plan on Issue`, `Create Response Ticket Issue`, `Search Related GitHub Issue`, `Add Lifecycle Comment on Issue`, `Close GitHub Issue`, `Label Issue Contained`) and select your `GitHub SentinelX Account` credential.

### 4.4 Notification Credentials Setup

The workflows use an outbound webhook notification design via environment variables:

- **Slack:** Create an Incoming Webhook in your SOC Slack workspace and set:
  - `SOC_NOTIFICATION_CHANNEL=slack`
  - `SOC_NOTIFICATION_WEBHOOK_URL=https://hooks.slack.com/services/...`
- **Discord:** Create a Channel Webhook in your SOC Discord server and set:
  - `SOC_NOTIFICATION_CHANNEL=discord`
  - `SOC_NOTIFICATION_WEBHOOK_URL=https://discord.com/api/webhooks/...`
- **Email (Optional Alternative):** Replace or extend the `Send SOC Notification` HTTP Request node with an `n8n-nodes-base.emailSend` node connected to an n8n SMTP credential if email alerts are preferred.
- **Unconfigured Mode:** When `SOC_NOTIFICATION_WEBHOOK_URL` is unset or still a placeholder, notifications are skipped safely without failing the workflow, and the callback records `notification.sent = false`.

---

## 5. Importing Workflows into n8n Cloud

1. Log in to your **n8n Cloud** workspace.
2. Click **Workflows → Add Workflow → Import from File**.
3. Import each file from `automation/workflows/`:
   - `workflow_a_triage.json`
   - `workflow_b_approval.json`
   - `workflow_c_lifecycle.json`
4. Open each imported workflow, bind the `GitHub SentinelX Account` credential to the GitHub nodes, and confirm all n8n variables from `automation/.env.example` are set.
5. Toggle each workflow to **Active**.
6. Copy the production webhook base URL (e.g. `https://<your-workspace>.app.n8n.cloud/webhook`) into FastAPI's `N8N_WEBHOOK_BASE_URL`.

---

## 6. Testing & Expected Responses

### 6.1 Automated Backend & Workflow Verification

Run the FastAPI test suite (from `apps/api` with Python 3.11+):
```bash
pytest -v
```

### 6.2 Manual Webhook Smoke Test (with `curl`)

Compute an HMAC-SHA256 signature and send a test payload to Workflow A:
```bash
BODY='{"incident_id":"550e8400-e29b-41d4-a716-446655440000","severity":"high","idempotency_key":"smoke-test-001"}'
SIG=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$N8N_WEBHOOK_SECRET" | awk '{print $2}')

curl -X POST "$N8N_WEBHOOK_BASE_URL/workflow_a_triage" \
  -H "Content-Type: application/json" \
  -H "X-N8N-Signature: $SIG" \
  -d "$BODY"
```

### 6.3 Expected Responses

- **Success (`200 OK`):**
  ```json
  {
    "status": "succeeded",
    "execution_id": "1234",
    "incident_id": "550e8400-e29b-41d4-a716-446655440000",
    "idempotency_key": "incident-created-550e8400-e29b-41d4-a716-446655440000",
    "external_reference": "https://github.com/magic-mina1/SentinelX-AI/issues/42",
    "callback_recorded": true
  }
  ```
- **Skipped Low/Medium Severity (`200 OK`):**
  ```json
  {
    "status": "succeeded",
    "skipped": true,
    "reason": "Severity 'medium' is below high/critical threshold"
  }
  ```
- **Duplicate Execution (`200 OK`):**
  ```json
  {
    "status": "duplicate",
    "duplicate": true,
    "idempotency_key": "incident-created-550e8400-e29b-41d4-a716-446655440000"
  }
  ```
- **Authentication Failure (`401 Unauthorized`):**
  ```json
  {
    "status": "unauthorized",
    "error": "Invalid X-N8N-Signature"
  }
  ```
- **Schema Validation Failure (`422 Unprocessable Entity`):**
  ```json
  {
    "status": "validation_error",
    "error": "Invalid webhook payload",
    "details": ["incident_id must be a valid UUID"]
  }
  ```
- **Backend/GitHub Failure (`404` / `409` / `502`):**
  Callback records `status: "failed"` with `error_message` in `automation_runs`, and the webhook returns the corresponding error JSON.
