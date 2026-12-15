$ErrorActionPreference = "Stop"
Write-Output "repairing task"
Unregister-ScheduledTask -TaskName "SentinelX-Backend-8000" -Confirm:$false -ErrorAction SilentlyContinue
$script = "C:\Users\Anton\SentinelX-AI\scripts\tasks\backend_8000.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`"" -WorkingDirectory "C:\Users\Anton\SentinelX-AI"
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "SentinelX-Backend-8000" -Action $action -Principal $principal -Settings $settings -Description "SentinelX backend on 8000 with same DB only if port free" -Force | Out-Null
Get-ScheduledTask -TaskName "SentinelX-Backend-8000" | Format-List TaskName, State, Actions, Principal | Select-Object -First 4
