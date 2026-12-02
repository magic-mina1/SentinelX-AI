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

## Delivery queue

Set `SENTINELX_SPOOL_DIR` to a private directory writable by the integration
account. The default is `.sentinelx-spool` next to the script. For a standard
installation, create that directory under `/var/ossec/integrations`, owned by
the account that runs the integration, with mode `0700`.

Alerts are queued before delivery and removed after an API acknowledgement,
including a duplicate acknowledgement. After restoring connectivity or fixing
credentials, replay the queue with the same endpoint and API key:

```bash
python custom-sentinelx.py --replay
```

A scheduled replay can use the same command with the integration account.
The queue contains raw alert data and requires the same access restrictions as
the original logs.
