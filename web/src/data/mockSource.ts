import type { BotStatus, DataSource, Position, Snapshot, Trade } from './types';

/**
 * Simulated bot that produces data in exactly the shape of the real API.
 * It back-fills a session of minute history on load, then emits a new
 * snapshot every minute (or faster, via setSpeed, for demos).
 */
export interface MockSource extends DataSource {
  kind: 'mock';
  readonly speed: number;
  setSpeed(multiplier: number): void;
}

const MIN = 60_000;
const STARTING_EQUITY = 25_000;
const HISTORY_MINUTES = 390; // one US trading session
const FEE_RATE = 0.0002;

const UNIVERSE: Array<[string, number]> = [
  ['AAPL', 228.4],
  ['NVDA', 142.1],
  ['TSLA', 251.3],
  ['MSFT', 418.9],
  ['AMD', 138.6],
  ['SPY', 592.2],
];

const round2 = (n: number) => Math.round(n * 100) / 100;

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function createMockSource(seed = Date.now()): MockSource {
  const rand = mulberry32(seed);
  const gauss = () => {
    let u = 0;
    let v = 0;
    while (u === 0) u = rand();
    while (v === 0) v = rand();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  };

  const prices = new Map(UNIVERSE);
  const positions = new Map<string, { qty: number; avg: number }>();
  const snapshots: Snapshot[] = [];
  const trades: Trade[] = [];
  let cash = STARTING_EQUITY;
  let realized = 0;
  let tradeSeq = 0;

  const startedAtMs = Math.floor(Date.now() / MIN) * MIN - HISTORY_MINUTES * MIN;
  let simMs = startedAtMs;

  // Real-time → sim-time mapping. At 1x, minutes land on real minute boundaries.
  let speed = 1;
  let anchorReal = Date.now();
  let anchorSim = Date.now();
  const simTarget = () => anchorSim + (Date.now() - anchorReal) * speed;

  function fill(ts: number, symbol: string, side: 'buy' | 'sell', qty: number) {
    const price = round2(prices.get(symbol)!);
    const fee = round2(qty * price * FEE_RATE);
    let pnl: number | null = null;
    const pos = positions.get(symbol);

    if (side === 'buy') {
      cash -= qty * price + fee;
      if (pos) {
        pos.avg = (pos.avg * pos.qty + price * qty) / (pos.qty + qty);
        pos.qty += qty;
      } else {
        positions.set(symbol, { qty, avg: price });
      }
    } else if (pos) {
      cash += qty * price - fee;
      pnl = round2((price - pos.avg) * qty - fee);
      realized += pnl;
      pos.qty -= qty;
      if (pos.qty <= 0) positions.delete(symbol);
    }

    trades.push({
      id: `SIM-${++tradeSeq}`,
      ts: new Date(ts).toISOString(),
      symbol,
      side,
      qty,
      price,
      fee,
      realizedPnl: pnl,
    });
  }

  function snapshot(ts: number) {
    let positionsValue = 0;
    let unrealized = 0;
    for (const [sym, p] of positions) {
      const px = prices.get(sym)!;
      positionsValue += px * p.qty;
      unrealized += (px - p.avg) * p.qty;
    }
    snapshots.push({
      ts: new Date(ts).toISOString(),
      equity: round2(cash + positionsValue),
      cash: round2(cash),
      positionsValue: round2(positionsValue),
      realizedPnl: round2(realized),
      unrealizedPnl: round2(unrealized),
    });
  }

  /** Simulate one minute: prices move, the "strategy" maybe trades, then snapshot. */
  function stepMinute() {
    const t0 = simMs;
    const regime = Math.sin(t0 / (MIN * 47)) * 0.00025; // slow trending phases

    for (const [sym, px] of prices) {
      const vol = sym === 'TSLA' || sym === 'NVDA' ? 0.0013 : 0.0008;
      prices.set(sym, Math.max(1, px * (1 + regime + vol * gauss())));
    }

    // Exits: take profit / stop loss / random time exit.
    for (const [sym, p] of [...positions]) {
      const ret = prices.get(sym)! / p.avg - 1;
      if (ret > 0.004 || ret < -0.003 || rand() < 0.03) {
        fill(t0 + Math.floor(rand() * 59_000), sym, 'sell', p.qty);
      }
    }

    // Entries: at most 3 concurrent positions, sized ~$2.5k–$6k.
    if (positions.size < 3 && rand() < 0.12) {
      const [sym] = UNIVERSE[Math.floor(rand() * UNIVERSE.length)];
      const px = prices.get(sym)!;
      const qty = Math.max(1, Math.floor((2500 + rand() * 3500) / px));
      fill(t0 + Math.floor(rand() * 59_000), sym, 'buy', qty);
    }

    simMs += MIN;
    snapshot(simMs);
  }

  function sync() {
    const target = simTarget();
    while (simMs + MIN <= target) stepMinute();
  }

  // Back-fill history up to now.
  snapshot(simMs);
  sync();

  const after = <T extends { ts: string }>(rows: T[], since?: string) =>
    since ? rows.filter((r) => r.ts > since) : rows.slice();

  return {
    kind: 'mock',
    get speed() {
      return speed;
    },
    setSpeed(multiplier: number) {
      anchorSim = simTarget();
      anchorReal = Date.now();
      speed = multiplier;
    },
    async getStatus(): Promise<BotStatus> {
      sync();
      return {
        state: 'running',
        mode: 'paper',
        startingEquity: STARTING_EQUITY,
        startedAt: new Date(startedAtMs).toISOString(),
        lastHeartbeat: new Date(simTarget()).toISOString(),
        message: 'Simulated data — set VITE_BOT_API_URL to connect the real bot',
      };
    },
    async getSnapshots(since) {
      sync();
      return after(snapshots, since);
    },
    async getTrades(since) {
      sync();
      return after(trades, since);
    },
    async getPositions(): Promise<Position[]> {
      sync();
      return [...positions].map(([symbol, p]) => {
        const lastPrice = round2(prices.get(symbol)!);
        return {
          symbol,
          qty: p.qty,
          avgPrice: round2(p.avg),
          lastPrice,
          marketValue: round2(lastPrice * p.qty),
          unrealizedPnl: round2((lastPrice - p.avg) * p.qty),
        };
      });
    },
  };
}
