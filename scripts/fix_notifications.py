#!/usr/bin/env python
import sqlite3, uuid
from datetime import UTC, datetime
db_path = "C:/Users/Anton/SentinelX-AI/sentinelx_dev.db"
conn = sqlite3.connect(db_path)
cur = conn.cursor()
cur.execute("SELECT COUNT(*) FROM notifications")
print("Total before:", cur.fetchone()[0])
cur.execute("SELECT COUNT(*) FROM notifications WHERE type = 'test_alert'")
print("test_alert before:", cur.fetchone()[0])
cur.execute("DELETE FROM notifications WHERE type = 'test_alert'")
print("Deleted test_alert:", cur.rowcount)
conn.commit()
cur.execute("SELECT COUNT(*) FROM notifications")
print("Total after delete:", cur.fetchone()[0])

incident_id = "615b1f3b5a7a480b99fd665ee48f20c7"
cur.execute("SELECT severity, title, summary FROM incidents WHERE id = ?", (incident_id,))
inc = cur.fetchone()
print("Incident:", inc)
cur.execute("SELECT id, full_name FROM users WHERE is_active = 1")
users = cur.fetchall()
print("Active users:", users)
cur.execute("SELECT COUNT(*) FROM notifications WHERE incident_id = ?", (incident_id,))
print("Existing notifications for incident:", cur.fetchone()[0])
if inc:
    severity, title, summary = inc
    for user_id, name in users:
        user_id = str(user_id)
        cur.execute("SELECT id FROM notifications WHERE user_id = ? AND incident_id = ?", (user_id, incident_id))
        if cur.fetchone() is None:
            cur.execute("""INSERT INTO notifications (id, user_id, type, severity, title, message, resource_type, resource_id, incident_id, channels, is_read, read_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (str(uuid.uuid4()), user_id, 'incident', severity, title, summary or title, 'incident', incident_id, incident_id, '["email"]', 0, None, datetime.now(UTC).isoformat()))
            print("Created for", name)
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM notifications")
    print("Total after backfill:", cur.fetchone()[0])
conn.close()
print("Done")
