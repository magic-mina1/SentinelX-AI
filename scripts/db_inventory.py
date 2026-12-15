import sqlite3
from pathlib import Path

for name in ["sentinelx_dev.db", "sentinelx_runtime_test.db", "sentinelx_checkpoints.db"]:
    path = Path(name)
    if not path.exists():
        continue
    conn = sqlite3.connect(name)
    tables = [r[0] for r in conn.execute("select name from sqlite_master where type='table' order by name")]
    print(f"\n== {name} ==")
    print("tables:", ", ".join(tables))
    for table in ["users", "security_events", "incidents", "investigations", "agent_runs", "evidence", "attack_techniques", "response_actions", "generated_reports"]:
        if table in tables:
            count = conn.execute(f"select count(*) from {table}").fetchone()[0]
            print(f"  {table}: {count}")
    conn.close()
