# Zeks-Casino
Gamble It

## Layout

| path | what |
|---|---|
| `web/` | Performance dashboard (Vite + React + TypeScript, TradingView lightweight-charts) |
| `docs/DATA_CONTRACT.md` | The JSON endpoints the bot exposes and the dashboard reads |

## Dashboard

```bash
cd web
npm install
npm run dev        # http://localhost:5173
```

With no config it runs on a built-in simulator (same data shape as the real
bot) so the UI can be built before the bot is ready. Use the 1× / 10× / 60×
buttons in the header to fast-forward simulated minutes.

To point it at the real bot, create `web/.env.local`:

```
VITE_BOT_API_URL=http://localhost:8000/api
```

The bot needs to serve `/status`, `/snapshots`, `/trades` and `/positions`
as described in [`docs/DATA_CONTRACT.md`](docs/DATA_CONTRACT.md) — most
importantly one account snapshot per minute.

What it shows:

- Equity, last-minute P&L, today, since start, realized vs open, max drawdown, win rate, % green minutes
- Per-minute equity chart (green above starting equity, red below) with a per-minute P&L histogram; hover any minute for exact values
- Minute log: every minute's equity, $ / % change, realized, open P&L and the fills in that minute
- Open positions and recent fills
- Status badges (running / paused / error, paper vs live) and a warning if no new minute arrives for 2½ minutes
