# Bot ⇄ Dashboard data contract

The dashboard in `web/` never talks to the broker directly. It reads four
JSON endpoints that the bot (or a small API next to it) serves. Until those
exist, the dashboard runs on a built-in simulator that produces data in exactly
this shape, so wiring up the real bot is just setting one env var:

```
# web/.env.local
VITE_BOT_API_URL=http://localhost:8000/api
```

All timestamps are ISO-8601 UTC strings (`2026-11-19T14:31:00.000Z`).
All money values are plain numbers in USD (not strings, not cents).

---

## 1. `GET /status`

Bot health and the baseline everything is measured against.

```json
{
  "state": "running",
  "mode": "paper",
  "startingEquity": 25000,
  "startedAt": "2026-11-19T14:30:00.000Z",
  "lastHeartbeat": "2026-11-19T20:59:42.000Z",
  "message": "optional human-readable note, e.g. last error"
}
```

| field | type | notes |
|---|---|---|
| `state` | `"running" \| "paused" \| "stopped" \| "error"` | |
| `mode` | `"paper" \| "live"` | shown as a badge so nobody confuses the two |
| `startingEquity` | number | account value when the bot started; used for total P&L and the chart's green/red baseline |
| `startedAt` | ISO string | |
| `lastHeartbeat` | ISO string | update this every loop iteration, even when nothing trades |
| `message` | string, optional | |

## 2. `GET /snapshots?since=<ISO>` ← the important one

**One row per minute.** At the top of every minute the bot records the account
state. This is what powers the per-minute chart and the minute log.

```json
[
  {
    "ts": "2026-11-19T14:31:00.000Z",
    "equity": 25012.48,
    "cash": 19870.10,
    "positionsValue": 5142.38,
    "realizedPnl": 8.20,
    "unrealizedPnl": 4.28
  }
]
```

| field | type | notes |
|---|---|---|
| `ts` | ISO string | **floored to the minute** (seconds = 0) |
| `equity` | number | cash + market value of open positions |
| `cash` | number | |
| `positionsValue` | number | market value of all open positions |
| `realizedPnl` | number | **cumulative** since `startedAt`, after fees |
| `unrealizedPnl` | number | open-position P&L at this minute |

- Sorted oldest → newest.
- `since` is optional. When given, return only rows with `ts` **strictly after** it.
  With no `since`, return the whole session (a few thousand rows is fine).
- Don't skip minutes while the bot is running, even if nothing happened —
  gaps look like the bot died.

## 3. `GET /trades?since=<ISO>`

Every fill.

```json
[
  {
    "id": "a1b2c3",
    "ts": "2026-11-19T14:31:27.512Z",
    "symbol": "NVDA",
    "side": "sell",
    "qty": 20,
    "price": 142.85,
    "fee": 0.57,
    "realizedPnl": 13.43
  }
]
```

| field | type | notes |
|---|---|---|
| `id` | string | unique, stable (broker order/fill id is fine) |
| `ts` | ISO string | exact fill time, not floored |
| `symbol` | string | |
| `side` | `"buy" \| "sell"` | |
| `qty` | number | always positive |
| `price` | number | fill price |
| `fee` | number | 0 if none |
| `realizedPnl` | number \| null | P&L this fill closed out (after fee); `null` for fills that only open/add to a position. Used for win rate. |

Same `since` rule as snapshots. Sorted oldest → newest.

## 4. `GET /positions`

Current open positions (no history).

```json
[
  {
    "symbol": "AAPL",
    "qty": 15,
    "avgPrice": 227.40,
    "lastPrice": 228.12,
    "marketValue": 3421.80,
    "unrealizedPnl": 10.80
  }
]
```

---

## Notes for implementation

- CORS: allow the dashboard's origin (`http://localhost:5173` in dev).
- The dashboard polls every 10 s and only asks for rows newer than what it has,
  so these endpoints stay cheap.
- If the bot is in Python, a ~40-line FastAPI app reading from SQLite (or
  wherever the bot logs) covers all four endpoints.
- The TypeScript types for all of this live in `web/src/data/types.ts`.
