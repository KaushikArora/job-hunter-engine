# Registers a daily 8:00 AM Windows Task Scheduler job for Job-Hunting Engine.
# By default it runs in SAFE `--mode draft` mode so you can inspect Gmail drafts first.
# Once tested and confident, change `$Mode = "draft"` below to `$Mode = "send"` and re-run.

$TaskName = "JobHunterEngine-Daily-8AM"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = (Get-Command python -ErrorAction Stop).Source
$Mode = "draft"   # <-- Flip to "send" only after verifying drafts & credentials.json

$CommandLine = "Set-Location '$ProjectDir'; & '$PythonExe' run_daily.py --mode $Mode --limit 15; & '$PythonExe' followup.py --mode $Mode"
$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -Command `"$CommandLine`""
$Trigger = New-ScheduledTaskTrigger -Daily -At 8:00AM
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Runs Job-Hunting Engine daily at 8:00 AM local time (mode: $Mode)." `
    -Force

Write-Host "[DONE] Registered scheduled task '$TaskName' at 8:00 AM daily (mode: $Mode)."
Write-Host "Inspect it with: Get-ScheduledTask -TaskName '$TaskName'"
Write-Host "Remove it with : Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
