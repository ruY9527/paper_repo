# PaperFlow 2026 - Register or Unregister Windows Scheduled Task
# StartWhenAvailable ensures missed runs catch up automatically on next boot.

param(
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$TaskName = "PaperFlow_Daily_Fetch",
    [string]$RunTime = "08:00",
    [switch]$AutoAnalyze,
    [switch]$AutoPublish,
    [switch]$Push,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Uninstall) {
    if ($existing) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "[OK] Unregistered scheduled task: $TaskName" -ForegroundColor Green
    } else {
        Write-Host "Scheduled task not found: $TaskName" -ForegroundColor Yellow
    }
    exit 0
}

$scriptPath = Join-Path $PSScriptRoot "run_daily_fetch.ps1"
if (-not (Test-Path $scriptPath)) {
    Write-Error "Cannot find run_daily_fetch.ps1: $scriptPath"
    exit 1
}

$argStr = "-NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" -ProjectRoot `"$ProjectRoot`""
if ($AutoAnalyze) { $argStr += " -AutoAnalyze" }
if ($AutoPublish) { $argStr += " -AutoPublish" }
if ($Push) { $argStr += " -Push" }

$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $argStr
$trigger = New-ScheduledTaskTrigger -Daily -At $RunTime
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited

if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed previous task: $TaskName"
}

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Description "PaperFlow 2026 daily fetch and pipeline (with missed-run catchup)" | Out-Null

Write-Host "[OK] Registered scheduled task '$TaskName' daily at $RunTime (StartWhenAvailable enabled)." -ForegroundColor Green
Write-Host "     Inspect: Get-ScheduledTask -TaskName '$TaskName' | Get-ScheduledTaskInfo"
