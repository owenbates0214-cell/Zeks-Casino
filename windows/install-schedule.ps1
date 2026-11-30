# Registers a Windows scheduled task that runs run-monitor.ps1 every hour, 7 AM to 9 PM,
# Monday to Friday, in this PC's local time. Re-running this replaces the old task.
#   Remove it with:  Unregister-ScheduledTask -TaskName "Zeks-Casino monitor" -Confirm:$false
$Script = Join-Path $PSScriptRoot "run-monitor.ps1"
$Name   = "Zeks-Casino monitor"

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Script`""
$days   = @("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $days -At "7:00AM"
# Repeat hourly for 14 hours (7 AM through 9 PM).
$trigger.Repetition = (New-ScheduledTaskTrigger -Once -At "7:00AM" `
    -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Hours 14)).Repetition
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings `
    -Description "Insider buys, 13D, FDA and RSI/MACD/MarketPilot indicators for the watchlist" -Force | Out-Null

Write-Host "Scheduled '$Name': hourly 7 AM - 9 PM, Mon-Fri." -ForegroundColor Green
Write-Host "Running it once now..."
Start-ScheduledTask -TaskName $Name
