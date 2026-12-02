# SentinelX AI — Wazuh Bridge (`apps/wazuh-bridge`)

Outbound-only Wazuh integration script that forwards alerts from Wazuh Manager to FastAPI (`POST /api/v1/integrations/wazuh/alerts`) over HTTPS.

## Local / Fixture Replay

```bash
export WAZUH_INGEST_API_KEY="dev-wazuh-api-key"
export SENTINELX_HOOK_URL="http://localhost:8000/api/v1/integrations/wazuh/alerts"
python custom-sentinelx.py fixtures/ssh_bruteforce.json
```

## Production Installation (Wazuh Manager)

1. Copy `custom-sentinelx.py` to `/var/ossec/integrations/custom-sentinelx.py` (`chmod 750`, `chown root:wazuh`).
2. Add the `<integration>` block from `config.example.xml` into `/var/ossec/etc/ossec.conf`.
3. Restart `wazuh-manager`.
