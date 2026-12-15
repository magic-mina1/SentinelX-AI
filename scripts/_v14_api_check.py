import json, urllib.request

API = "http://127.0.0.1:8000/api/v1"
req = urllib.request.Request(
    API + "/auth/login",
    data=json.dumps({"email": "admin@sentinelx.local", "password": "SentinelX123!"}).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=15) as resp:
    token = json.loads(resp.read().decode())["access_token"]
print("TOKEN_OK", token[:12])
open("scripts/_v14_token.txt", "w").write(token)

def get(path):
    r = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(r, timeout=15) as resp:
        return json.loads(resp.read().decode())

print("ME", json.dumps(get("/auth/me"))[:300])
print("TELEMETRY", json.dumps(get("/telemetry/status")))
print("MAS_STATUS", json.dumps(get("/mas/status"))[:400])
