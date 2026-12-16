$ErrorActionPreference = "Stop"
$root = "C:\Users\Anton\SentinelX-AI"
Set-Location $root
$logDir = "$root\artifacts\quality-audit"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

git config --local http.version HTTP/1.1
git config --local http.postBuffer 524288000
git config --local http.lowSpeedLimit 1000
git config --local http.lowSpeedTime 60
git config --local http.timeout 600
git config --local pack.windowMemory 512m
git config --local pack.packSizeLimit 2g
git config --local transfer.fsckObjects false

$commits = @(git rev-list --reverse fork/develop..develop)
$total = $commits.Count
Write-Output "Total commits to push: $total"

if ($total -eq 0) {
  Write-Output "Nothing to push - skipping Stage A."
} else {
  $batchSize = 10
  $batches = @()
  for ($i = 0; $i -lt $total; $i += $batchSize) {
    $end = [Math]::Min($i + $batchSize - 1, $total - 1)
    $target = $commits[$end]
    $batches += @{
      Name   = "batch_$($batches.Count + 1)"
      Start  = $i + 1
      End    = $end + 1
      Target = $target
    }
  }

  foreach ($b in $batches) {
    $outFile = Join-Path $logDir "v24_$($b.Name)_out.txt"
    $errFile = Join-Path $logDir "v24_$($b.Name)_err.txt"
    Write-Output "=== $($b.Name): commits $($b.Start)..$($b.End) -> $($b.Target.Substring(0,8)) ==="

    $proc = Start-Process -FilePath "git" `
      -ArgumentList "push","--no-thin","fork","$($b.Target):refs/heads/develop" `
      -NoNewWindow -PassThru `
      -RedirectStandardOutput $outFile `
      -RedirectStandardError  $errFile

    $timeout = 400
    if (-not $proc.WaitForExit($timeout * 1000)) {
      Write-Output "TIMEOUT on $($b.Name) after ${timeout}s - killing"
      try { $proc.Kill() } catch {}
      Get-Content $outFile -ErrorAction SilentlyContinue
      Get-Content $errFile -ErrorAction SilentlyContinue
      exit 124
    }

    Write-Output "EXIT ($($b.Name)) = $($proc.ExitCode)"
    Get-Content $outFile -ErrorAction SilentlyContinue
    Get-Content $errFile -ErrorAction SilentlyContinue

    if ($proc.ExitCode -ne 0) {
      Write-Output "STOP: $($b.Name) failed with exit $($proc.ExitCode)."
      exit $proc.ExitCode
    }
  }
}
Write-Output "ALL_BATCHES_DONE"