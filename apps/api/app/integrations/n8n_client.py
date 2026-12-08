"""Authenticated n8n webhook client with HMAC-SHA256 signing."""

import hashlib
import hmac
import json
from typing import Any

import httpx

from app.core.config import get_settings


class N8nClient:
    """Sends signed webhook payloads to n8n Cloud workflows."""

    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.n8n_webhook_base_url.rstrip("/")
        self.secret = settings.n8n_webhook_secret
        self.timeout = settings.n8n_timeout_seconds

    def _sign_payload(self, raw_body: bytes) -> str:
        return hmac.new(self.secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()

    async def trigger_workflow(
        self, workflow_name: str, payload: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        """Trigger an n8n workflow. Returns (status, response_payload)."""
        if not self.base_url:
            return "triggered", {
                "mode": "dry_run",
                "workflow_name": workflow_name,
                "message": "N8N_WEBHOOK_BASE_URL not configured; recorded locally",
            }

        url = f"{self.base_url}/{workflow_name.lstrip('/')}"
        raw_body = json.dumps(payload, default=str, separators=(",", ":")).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.secret}",
            "X-SentinelX-Webhook-Key": self.secret,
            "X-N8N-Signature": self._sign_payload(raw_body),
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(url, content=raw_body, headers=headers)
                resp.raise_for_status()
                data = resp.json() if resp.content else {"status_code": resp.status_code}
                return "succeeded", data if isinstance(data, dict) else {"result": data}
        except httpx.HTTPStatusError as exc:
            return "failed", {"status_code": exc.response.status_code}
        except (httpx.RequestError, ValueError):
            return "failed", {"error": "Webhook request failed or returned invalid JSON"}
