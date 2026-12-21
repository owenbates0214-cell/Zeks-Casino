# One-time setup on Windows: installs Git and Python, downloads the Zeks-Casino code to
# %USERPROFILE%\Zeks-Casino, and checks that the indicators run. Safe to re-run: it updates
# an existing copy instead of downloading again. See windows/SETUP.md.
$ErrorActionPreference = "Stop"
$Repo   = "https://github.com/owenbates0214-cell/Zeks-Casino.git"
$Branch = "claude/blissful-darwin-rybb7x"
$Dest   = Join-Path $env:USERPROFILE "Zeks-Casino"

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}

Write-Host "1/4 Git" -ForegroundColor Cyan
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
    Refresh-Path
}

Write-Host "2/4 Python" -ForegroundColor Cyan
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py -or $py.Source -like "*WindowsApps*") {
    winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
    Refresh-Path
}

Write-Host "3/4 Zeks-Casino code -> $Dest" -ForegroundColor Cyan
if (Test-Path (Join-Path $Dest ".git")) {
    git -C $Dest fetch origin $Branch
    git -C $Dest checkout $Branch
    git -C $Dest pull --ff-only origin $Branch
} else {
    # The repo is private: Git opens a GitHub sign-in window the first time.
    git clone --branch $Branch $Repo $Dest
}

Write-Host "4/4 Test run" -ForegroundColor Cyan
Push-Location $Dest
python indicators.py UPST GLXY LPG
Pop-Location

Write-Host ""
Write-Host "Done. Next: schedule it with" -ForegroundColor Green
Write-Host "  powershell -ExecutionPolicy Bypass -File `"$Dest\windows\install-schedule.ps1`""
