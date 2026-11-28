import { useEffect, useState } from 'react';
import type { BotStatus, DataSource, Position, Snapshot, Trade } from './types';

export interface BotData {
  status: BotStatus | null;
  snapshots: Snapshot[];
  trades: Trade[];
  positions: Position[];
  error: string | null;
  lastFetch: number | null;
  loading: boolean;
}

function mergeById<T>(existing: T[], incoming: T[], key: (r: T) => string, ts: (r: T) => string) {
  if (incoming.length === 0) return existing;
  const seen = new Set(existing.map(key));
  const fresh = incoming.filter((r) => !seen.has(key(r)));
  if (fresh.length === 0) return existing;
  return [...existing, ...fresh].sort((a, b) => (ts(a) < ts(b) ? -1 : ts(a) > ts(b) ? 1 : 0));
}

/** Loads full history once, then polls for rows newer than what we have. */
export function useBotData(source: DataSource, pollMs: number): BotData {
  const [data, setData] = useState<BotData>({
    status: null,
    snapshots: [],
    trades: [],
    positions: [],
    error: null,
    lastFetch: null,
    loading: true,
  });

  useEffect(() => {
    let cancelled = false;
    let snaps: Snapshot[] = [];
    let fills: Trade[] = [];
    let inFlight = false;

    async function tick() {
      if (inFlight) return;
      inFlight = true;
      try {
        const [status, newSnaps, newFills, positions] = await Promise.all([
          source.getStatus(),
          source.getSnapshots(snaps.at(-1)?.ts),
          source.getTrades(fills.at(-1)?.ts),
          source.getPositions(),
        ]);
        if (cancelled) return;
        snaps = mergeById(snaps, newSnaps, (s) => s.ts, (s) => s.ts);
        fills = mergeById(fills, newFills, (t) => t.id, (t) => t.ts);
        setData({
          status,
          snapshots: snaps,
          trades: fills,
          positions,
          error: null,
          lastFetch: Date.now(),
          loading: false,
        });
      } catch (err) {
        if (cancelled) return;
        setData((d) => ({ ...d, error: err instanceof Error ? err.message : String(err), loading: false }));
      } finally {
        inFlight = false;
      }
    }

    tick();
    const id = setInterval(tick, pollMs);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [source, pollMs]);

  return data;
}
