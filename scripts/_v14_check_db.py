import sqlite3
for path in ["sentinelx_dev.db", "apps/api/sentinelx_dev.db"]:
    print("==", path)
    try:
        c = sqlite3.connect(path)
        tables = [r[0] for r in c.execute("select name from sqlite_master where type='table'")]
        for t in ["security_events", "incidents", "notifications", "users"]:
            print(t, c.execute(f"select count(*) from {t}").fetchone()[0] if t in tables else "MISSING")
        if "notifications" in tables:
            print("test_alert", c.execute("select count(*) from notifications where type='test_alert'").fetchone()[0])
        if "incidents" in tables:
            print("incidents:", c.execute("select title, severity, status from incidents").fetchall())
    except Exception as e:
        print("ERR", e)
