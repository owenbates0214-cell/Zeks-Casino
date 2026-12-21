# Running Zeks-Casino on your Windows PC (with Jarvis)

How the pieces split up:

| Who | Does what |
|---|---|
| **Windows Task Scheduler** | Runs the monitor every hour, 7 AM to 9 PM, Monday to Friday, and pops up a notification when it finds something new |
| **The monitor** (`monitor.py`) | Insider buys (SEC Form 4), activist stakes (13D), FDA approvals, plus RSI, MACD and Jonathan's MarketPilot indicators for every watchlist stock. Writes `reports\latest.md` |
| **Jarvis** | Reads the reports on your PC and answers questions about them |
| **Claude (cloud)** | Builds and updates the tools. The monitor pulls updates automatically every run |

Nothing here places trades. It only reads public data and writes reports.

## 1. Install and download (once)

Open PowerShell and paste these one at a time.

Install Git and Python:
```powershell
winget install --id Git.Git -e
```
```powershell
winget install --id Python.Python.3.12 -e
```

**Close PowerShell and open a new window**, then download the code. The repo is private, so Git opens a GitHub sign-in the first time:
```powershell
git clone --branch claude/blissful-darwin-rybb7x https://github.com/owenbates0214-cell/Zeks-Casino.git "$env:USERPROFILE\Zeks-Casino"
```

Test it. You should see an RSI/MACD table:
```powershell
cd "$env:USERPROFILE\Zeks-Casino"; python indicators.py --all UPST GLXY LPG
```

(`windows\setup.ps1` does all of step 1 in one go if you prefer, and updates an existing copy if you run it again.)

## 2. Schedule the monitor (once)

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\Zeks-Casino\windows\install-schedule.ps1"
```

This runs it once straight away. The first run takes several minutes (it checks about 80 tickers against the SEC) and reports everything from the last 30 days. After that, each run only reports what's new.

- Latest report: `%USERPROFILE%\Zeks-Casino\reports\latest.md`
- Run log: `%USERPROFILE%\Zeks-Casino\reports\monitor.log`
- Run it by hand: `Start-ScheduledTask -TaskName "Zeks-Casino monitor"`
- Turn it off: `Unregister-ScheduledTask -TaskName "Zeks-Casino monitor" -Confirm:$false`

The hours use your PC's clock. The 7 AM to 9 PM window is meant as US Eastern time; edit `install-schedule.ps1` if you're in another time zone.

## 3. Use Jarvis with the reports

With Jarvis open (`jarvis gui`), ask it things like:

- *Read `C:\Users\<you>\Zeks-Casino\reports\latest.md` and list the new insider buys, biggest first.*
- *From that report, which stocks have RSI under 35 and an insider buy?*
- *Run `python indicators.py --all TEAM DINO` in `C:\Users\<you>\Zeks-Casino` and explain the result.*

Jarvis needs its file and shell tools for this. If it says it can't read files, run `jarvis doctor` and enable `file_read` and `shell_exec`.

**Optional, a daily Jarvis summary at 4:35 PM Eastern.** Jarvis's scheduler uses UTC, so `35 21` is 4:35 PM EST (change to `35 20` during daylight saving time):
```powershell
jarvis scheduler create "Read C:\Users\<you>\Zeks-Casino\reports\latest.md and give me a short summary of today's new insider buys and which ones have RSI under 40 or a bullish MACD cross." --type cron --value "35 21 * * 1-5" --tools file_read
```
```powershell
jarvis scheduler start
```

Jarvis runs on a small local model, so double-check its summaries against the report itself.

## 4. TradingAgents research briefs (optional)

Install TradingAgents (needs Node.js 22+, which you installed for Jarvis):
```powershell
npm i -g @tauric/tradingagents
```
Store your Tauric key. It asks for it hidden; don't paste it anywhere else:
```powershell
tradingagents key tauric
```
Then write briefs on the top setups to `reports\research\`:
```powershell
cd "$env:USERPROFILE\Zeks-Casino"; python research.py UPST GLXY LPG PRE TEAM
```

The free Tauric tier covers about three briefs a day.
