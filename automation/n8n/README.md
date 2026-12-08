# n8n workflows

`sentinelx-soc-notifications.json` handles the three webhooks the API calls
(`{N8N_WEBHOOK_BASE_URL}/{workflow_name}`):

| Webhook path | Event |
| --- | --- |
| `workflow_a_triage` | `incident.created` |
| `workflow_b_approval` | `response_action.approved` |
| `workflow_c_lifecycle` | `incident.closed` |

Each webhook sends a Telegram message, then responds with
`{"status": "accepted", "execution_id": ...}` (stored as `external_reference`).

## Setup

1. Import the JSON into n8n Cloud.
2. Header Auth credential on all three webhooks: name `X-SentinelX-Webhook-Key`,
   value = `N8N_WEBHOOK_SECRET` from the API `.env`. Wrong or missing key returns 403.
3. Telegram credential (bot token) and Chat ID on `Telegram Alert`
   (the file ships with the placeholder `YOUR_CHAT_ID`). Parse mode is HTML.
4. Publish the workflow, then set in the API `.env`:
   `N8N_WEBHOOK_BASE_URL=https://<instance>.app.n8n.cloud/webhook`.

## Known limitation

The API also sends an HMAC-SHA256 signature (`X-N8N-Signature`); this workflow
verifies the shared key only. Full signature verification is planned.
Never commit the bot token, chat ID or webhook secret.
