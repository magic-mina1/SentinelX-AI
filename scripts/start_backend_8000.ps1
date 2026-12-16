$ErrorActionPreference = 'Stop'
$root = 'C:\Users\Anton\SentinelX-AI'
$env:DATABASE_URL = 'sqlite+aiosqlite:///C:/Users/Anton/SentinelX-AI/sentinelx_dev.db'
$env:PYTHONPATH = "$root;$root\apps\api"
$secretPath = Join-Path $env:USERPROFILE '.config\nvidia\agent.env'
$jarvisSecretPath = Join-Path $env:USERPROFILE '.config\jarvisai\agent.env'
$env:NVIDIA_API_KEY = ''
$env:JARVISAI_API_KEY = ''
$env:JARVISAI_BASE_URL = 'https://jarvisai.to/v1'
$env:JARVISAI_MODEL = 'gpt-6.1-sol'
$env:JARVISAI_FALLBACK_MODEL = 'gpt-6-astra'
$env:ANTHROPIC_API_KEY = ''
$env:LLM_PROVIDER = 'nvidia'
$env:LLM_BASE_URL = 'https://integrate.api.nvidia.com/v1'
$env:LLM_MODEL = 'moonshotai/kimi-k3.1-pro'

if (Test-Path -LiteralPath $secretPath) {
    $keyLines = @(Get-Content -LiteralPath $secretPath | Where-Object { $_ -match '^\s*NVIDIA_API_KEY\s*=' })
    if ($keyLines.Count -eq 1) {
        $candidate = $keyLines[0] -replace '^\s*NVIDIA_API_KEY\s*=\s*', ''
        $candidate = $candidate.Trim()
        if ($candidate.Length -ge 2 -and $candidate[0] -eq $candidate[$candidate.Length - 1] -and ($candidate[0] -eq [char]39 -or $candidate[0] -eq [char]34)) {
            $candidate = $candidate.Substring(1, $candidate.Length - 2)
        }
        $isPlaceholder = $candidate -match '(?i)(<your_api_key>|your_api_key|placeholder|changeme|xxxx|\.\.\.)'
        if ($candidate -and -not $isPlaceholder) {
            $env:NVIDIA_API_KEY = $candidate
            Write-Output 'NVIDIA_API_KEY loaded from the user-only secret file.'
        } else {
            Write-Warning 'NVIDIA_API_KEY in the secret file is empty or a placeholder; NVIDIA features will report not configured.'
        }
        Remove-Variable candidate, keyLines, isPlaceholder
    } else {
        Write-Warning 'The NVIDIA secret file must contain exactly one NVIDIA_API_KEY entry; NVIDIA features will report not configured.'
    }
} else {
    Write-Warning 'The NVIDIA secret file is missing; NVIDIA features will report not configured.'
}

if (Test-Path -LiteralPath $jarvisSecretPath) {
    $jarvisLines = @(Get-Content -LiteralPath $jarvisSecretPath | Where-Object { $_ -match '^\s*JARVISAI_API_KEY\s*=' })
    if ($jarvisLines.Count -eq 1) {
        $jarvisCandidate = $jarvisLines[0] -replace '^\s*JARVISAI_API_KEY\s*=\s*', ''
        $jarvisCandidate = $jarvisCandidate.Trim()
        if ($jarvisCandidate.Length -ge 2 -and $jarvisCandidate[0] -eq $jarvisCandidate[$jarvisCandidate.Length - 1] -and ($jarvisCandidate[0] -eq [char]39 -or $jarvisCandidate[0] -eq [char]34)) {
            $jarvisCandidate = $jarvisCandidate.Substring(1, $jarvisCandidate.Length - 2)
        }
        $jarvisPlaceholder = $jarvisCandidate -match '(?i)(<your_api_key>|your_api_key|placeholder|changeme|xxxx|\.\.\.)'
        if ($jarvisCandidate -and -not $jarvisPlaceholder) {
            $env:JARVISAI_API_KEY = $jarvisCandidate
            Write-Output 'JarvisAI backup key loaded from the user-only secret file.'
        } else {
            Write-Warning 'JarvisAI backup key is empty or a placeholder; the backup provider will report not configured.'
        }
        Remove-Variable jarvisCandidate, jarvisLines, jarvisPlaceholder
    } else {
        Write-Warning 'The JarvisAI secret file must contain exactly one JARVISAI_API_KEY entry; the backup will report not configured.'
    }
} else {
    Write-Warning 'The JarvisAI secret file is missing; the backup provider will report not configured.'
}

Set-Location $root
& "$root\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
