# Zeks-Casino

A trading bot plus a web dashboard that shows its performance minute by minute.

- **Owen** (`owenbates0214-cell`) builds the trading bot.
- **jjack26** builds the dashboard in `web/`.

## Layout

| path | what |
|---|---|
| `web/` | Dashboard: Vite + React + TypeScript, charts via `lightweight-charts` v4 |
| `docs/DATA_CONTRACT.md` | **The interface between the bot and the dashboard.** Read this before touching either side. |
| `.claude/launch.json` | Dev server config for Claude Code's preview (`zeks-dashboard`) |
| `.vscode/` | Opening the folder in VS Code auto-installs and starts the dashboard |

## How the two halves connect

The bot exposes four JSON endpoints: `/status`, `/snapshots`, `/trades`, `/positions`.
The most important one is `/snapshots`: one row of account equity, cash, and realized
and unrealized P&L **every minute**. Field names, types and the `since` query param are
specified in `docs/DATA_CONTRACT.md`; the matching TypeScript types are in
`web/src/data/types.ts`. If you change one, change the other and the doc in the same commit.

The dashboard reads `VITE_BOT_API_URL` from `web/.env.local`. When it's unset it uses
the built-in simulator in `web/src/data/mockSource.ts`, which produces the same shape.

## Commands

```bash
cd web
npm install
npm run dev        # http://localhost:5173
npm run build      # type-check + production build; run before pushing
```

## Working rules

- Work on a branch and open a PR into `main`; don't push to `main` directly.
- Never commit API keys or broker credentials. Use `.env` / `.env.local` (git-ignored).
- The bot's paper vs live mode must be reported in `/status` → `mode`; the dashboard
  shows it as a badge so nobody mistakes live money for paper.
- Timestamps are ISO-8601 UTC; snapshot `ts` is floored to the minute.

## Market intelligence (monitor)

Requirements for the market intelligence system (SEC filings, catalyst calendar, insiders, options, political and
government data, alerts) are in **[docs/MARKET_INTELLIGENCE_UPGRADE.md](docs/MARKET_INTELLIGENCE_UPGRADE.md)**. Read
it before changing `monitor.py`, `catalysts.py`, `indicators.py` or `research.py`. Progress and verified research are
in `docs/INTELLIGENCE_STATUS.md`. Research only: nothing here places trades; live trading stays disabled unless the
owner explicitly authorizes it.
