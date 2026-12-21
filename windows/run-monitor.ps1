# Runs the insider/FDA monitor (with RSI, MACD and MarketPilot indicators) and pops up a
# Windows notification when it finds anything new. Task Scheduler runs this every hour.
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Log = Join-Path $Root "reports\monitor.log"
New-Item -ItemType Directory -Force -Path (Join-Path $Root "reports") | Out-Null

# Pick up any new indicators or fixes pushed to the branch (ignore failures, e.g. offline).
git pull --ff-only --autostash --quiet 2>$null  # state.json changes locally each run

$env:PYTHONUTF8 = "1"  # Windows Python defaults to cp1252, which cannot write the report's symbols
"=== $(Get-Date -Format s) ===" | Add-Content $Log
python monitor.py --new-only *>> $Log
$report = Join-Path $Root "reports\latest.md"
if (-not (Test-Path $report)) { exit 1 }

$m = Select-String -Path $report -Pattern "New since last run: (\d+)" | Select-Object -Last 1
$new = if ($m) { [int]$m.Matches[0].Groups[1].Value } else { 0 }
if ($new -gt 0) {
    $buys = (Select-String -Path $report -Pattern "open-market BUY" | Measure-Object).Count
    Add-Type -AssemblyName System.Windows.Forms
    $n = New-Object System.Windows.Forms.NotifyIcon
    $n.Icon = [System.Drawing.SystemIcons]::Information
    $n.Visible = $true
    $n.ShowBalloonTip(15000, "Zeks-Casino monitor",
        "$new new item(s), $buys insider buy line(s). Open reports\latest.md or ask Jarvis.", "Info")
    Start-Sleep -Seconds 16
    $n.Dispose()
}
