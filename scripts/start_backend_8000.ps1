$ErrorActionPreference = 'Stop'
$root = 'C:\Users\Anton\SentinelX-AI'
$env:DATABASE_URL = 'sqlite+aiosqlite:///C:/Users/Anton/SentinelX-AI/sentinelx_dev.db'
$env:PYTHONPATH = "$root;$root\apps\api"
Set-Location $root
& "$root\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
