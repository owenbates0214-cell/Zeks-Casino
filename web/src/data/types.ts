// Shapes the bot API returns. Keep in sync with docs/DATA_CONTRACT.md.

export type BotState = 'running' | 'paused' | 'stopped' | 'error';

export interface BotStatus {
  state: BotState;
  mode: 'paper' | 'live';
  startingEquity: number;
  startedAt: string;
  lastHeartbeat: string;
  message?: string;
}

/** Account state at the top of one minute. */
export interface Snapshot {
  ts: string;
  equity: number;
  cash: number;
  positionsValue: number;
  /** Cumulative since startedAt, after fees. */
  realizedPnl: number;
  unrealizedPnl: number;
}

export interface Trade {
  id: string;
  ts: string;
  symbol: string;
  side: 'buy' | 'sell';
  qty: number;
  price: number;
  fee: number;
  /** P&L closed by this fill, or null if it only opened/added. */
  realizedPnl: number | null;
}

export interface Position {
  symbol: string;
  qty: number;
  avgPrice: number;
  lastPrice: number;
  marketValue: number;
  unrealizedPnl: number;
}

export interface DataSource {
  kind: 'mock' | 'http';
  getStatus(): Promise<BotStatus>;
  /** Rows with ts strictly after `since` (all rows if omitted), oldest first. */
  getSnapshots(since?: string): Promise<Snapshot[]>;
  getTrades(since?: string): Promise<Trade[]>;
  getPositions(): Promise<Position[]>;
}
