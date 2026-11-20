import type { BotStatus, DataSource, Position, Snapshot, Trade } from './types';

/** Reads the bot's JSON API described in docs/DATA_CONTRACT.md. */
export function createHttpSource(baseUrl: string): DataSource {
  const base = baseUrl.replace(/\/+$/, '');

  async function get<T>(path: string): Promise<T> {
    const res = await fetch(base + path, { cache: 'no-store' });
    if (!res.ok) throw new Error(`${path} → HTTP ${res.status}`);
    return (await res.json()) as T;
  }

  const since = (ts?: string) => (ts ? `?since=${encodeURIComponent(ts)}` : '');

  return {
    kind: 'http',
    getStatus: () => get<BotStatus>('/status'),
    getSnapshots: (ts) => get<Snapshot[]>('/snapshots' + since(ts)),
    getTrades: (ts) => get<Trade[]>('/trades' + since(ts)),
    getPositions: () => get<Position[]>('/positions'),
  };
}
