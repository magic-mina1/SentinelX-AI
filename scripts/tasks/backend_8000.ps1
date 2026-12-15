$ErrorActionPreference = "Stop"
$root = "C:\Users\Anton\SentinelX-AI"
$env:DATABASE_URL = "sqlite+aiosqlite:///C:/Users/Anton/SentinelX-AI/sentinelx_dev.db"
$env:PYTHONPATH = "$root;$root\apps\api"

function PortInUse {
    param([int]$Port)
    try {
        $conn = [System.Net.NetworkInformation.TcpConnection]::GetActiveTcpConnections() | Where-Object { $_.LocalEndPoint.Port -eq $Port -and -not $_.State -eq "Listen" }
        # use netsh/listen instead: more reliable on Windows
        $l = netstat -ano | Select-String -Pattern ("\s+$Port\s") | Where-Object { $_ -match "LISTENING" }
        return -not [string]::IsNullOrWhiteSpace($l)
    } catch {
        $l = netstat -ano | Select-String -Pattern ("\s+$Port\s") | Where-Object { $_ -match "LISTENING" }
        return -not [string]::IsNullOrWhiteSpace($l)
    }
}

if (PortInUse -Port 8000) {
    Write-Output "port 8000 already in use - skipping"
    exit 0
}

Set-Location $root
Start-Process -FilePath "python" -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" -WorkingDirectory $root -WindowStyle Hidden
Write-Output "started uvicorn on 8000"
