import type { BotStatus, Snapshot, Trade } from '../data/types';

export const MINUTE_MS = 60_000;

export interface Metrics {
  equity: number;
  startingEquity: number;
  totalPnl: number;
  totalPnlPct: number;
  dayPnl: number;
  dayPnlPct: number;
  lastMinutePnl: number;
  lastMinutePct: number;
  realizedPnl: number;
  unrealizedPnl: number;
  maxDrawdown: number;
  maxDrawdownPct: number;
  currentDrawdownPct: number;
  bestMinute: number;
  worstMinute: number;
  greenMinutesPct: number;
  closedTrades: number;
  winRate: number;
  avgWin: number;
  avgLoss: number;
  totalFees: number;
}

const pct = (num: number, den: number) => (den ? (num / den) * 100 : 0);

export function computeMetrics(snaps: Snapshot[], trades: Trade[], status: BotStatus | null): Metrics | null {
  const last = snaps.at(-1);
  if (!last) return null;
  const prev = snaps.at(-2) ?? last;
  const startingEquity = status?.startingEquity ?? snaps[0].equity;

  const today = new Date(last.ts).toDateString();
  const dayStart = snaps.find((s) => new Date(s.ts).toDateString() === today) ?? snaps[0];

  let peak = -Infinity;
  let maxDrawdown = 0;
  let maxDrawdownPct = 0;
  let best = 0;
  let worst = 0;
  let green = 0;
  for (let i = 0; i < snaps.length; i++) {
    const eq = snaps[i].equity;
    if (eq > peak) peak = eq;
    const dd = peak - eq;
    if (dd > maxDrawdown) {
      maxDrawdown = dd;
      maxDrawdownPct = pct(dd, peak);
    }
    if (i > 0) {
      const d = eq - snaps[i - 1].equity;
      if (d > best) best = d;
      if (d < worst) worst = d;
      if (d > 0) green++;
    }
  }

  const closed = trades.filter((t) => t.realizedPnl !== null);
  const wins = closed.filter((t) => (t.realizedPnl ?? 0) > 0);
  const losses = closed.filter((t) => (t.realizedPnl ?? 0) <= 0);
  const sum = (ts: Trade[]) => ts.reduce((a, t) => a + (t.realizedPnl ?? 0), 0);

  return {
    equity: last.equity,
    startingEquity,
    totalPnl: last.equity - startingEquity,
    totalPnlPct: pct(last.equity - startingEquity, startingEquity),
    dayPnl: last.equity - dayStart.equity,
    dayPnlPct: pct(last.equity - dayStart.equity, dayStart.equity),
    lastMinutePnl: last.equity - prev.equity,
    lastMinutePct: pct(last.equity - prev.equity, prev.equity),
    realizedPnl: last.realizedPnl,
    unrealizedPnl: last.unrealizedPnl,
    maxDrawdown,
    maxDrawdownPct,
    currentDrawdownPct: pct(peak - last.equity, peak),
    bestMinute: best,
    worstMinute: worst,
    greenMinutesPct: pct(green, Math.max(1, snaps.length - 1)),
    closedTrades: closed.length,
    winRate: pct(wins.length, closed.length),
    avgWin: wins.length ? sum(wins) / wins.length : 0,
    avgLoss: losses.length ? sum(losses) / losses.length : 0,
    totalFees: trades.reduce((a, t) => a + t.fee, 0),
  };
}

/** Trades bucketed by the minute snapshot they land in: (prev.ts, snap.ts]. */
export function tradesByMinute(trades: Trade[]): Map<number, Trade[]> {
  const map = new Map<number, Trade[]>();
  for (const t of trades) {
    const key = Math.ceil(Date.parse(t.ts) / MINUTE_MS) * MINUTE_MS;
    const list = map.get(key);
    if (list) list.push(t);
    else map.set(key, [t]);
  }
  return map;
}
