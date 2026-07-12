# Run this script as Administrator to register the bot as a startup service
# Usage: Right-click → "Run with PowerShell as Administrator"

$TaskName = "PostGenie Bot"
$BotDir   = "C:\Users\Lenovo\postcraft-bot"
$BatFile  = "$BotDir\run_bot_forever.bat"

# Remove existing task if it exists
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue

# Create the scheduled task action
$Action = New-ScheduledTaskAction `
    -Execute "cmd.exe" `
    -Argument "/c `"$BatFile`"" `
    -WorkingDirectory $BotDir

# Trigger: run at system startup
$Trigger = New-ScheduledTaskTrigger -AtStartup

# Settings: run hidden, auto-restart on failure, run whether logged on or not
$Settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Hours 0) `
    -RestartCount 99 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable

# Register the task under SYSTEM account (runs even when no user is logged in)
Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -RunLevel Highest `
    -User "SYSTEM" `
    -Force

Write-Host ""
Write-Host "✅ PostGenie Bot registered as a startup service!" -ForegroundColor Green
Write-Host "   It will start automatically on every reboot." -ForegroundColor Cyan
Write-Host ""
Write-Host "Useful commands:" -ForegroundColor Yellow
Write-Host "  Start now  : Start-ScheduledTask  -TaskName '$TaskName'"
Write-Host "  Stop       : Stop-ScheduledTask   -TaskName '$TaskName'"
Write-Host "  Status     : Get-ScheduledTask    -TaskName '$TaskName' | Select-Object TaskName, State"
Write-Host "  Unregister : Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
