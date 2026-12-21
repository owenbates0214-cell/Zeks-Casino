import { useMemo } from 'react';
import type { DataSource } from './data/types';
import { useBotData } from './data/useBotData';
import { computeMetrics } from './lib/metrics';
import { Header } from './components/Header';
import { StatCards } from './components/StatCards';
import { EquityChart } from './components/EquityChart';
import { MinuteLog } from './components/MinuteLog';
import { PositionsTable, TradesTable } from './components/Tables';

export function App({ source, pollMs }: { source: DataSource; pollMs: number }) {
  const { status, snapshots, trades, positions, error, lastFetch, loading } = useBotData(source, pollMs);
  const metrics = useMemo(() => computeMetrics(snapshots, trades, status), [snapshots, trades, status]);

  return (
    <div className="app">
      <Header source={source} status={status} lastSnapshot={snapshots.at(-1)} lastFetch={lastFetch} error={error} />

      {loading && <p className="empty">Loading…</p>}
      {!loading && !metrics && <p className="empty">No minute snapshots yet. They appear once the bot starts logging.</p>}

      {metrics && (
        <main className="grid">
          <StatCards m={metrics} />
          <EquityChart snapshots={snapshots} startingEquity={metrics.startingEquity} />
          <div className="cols">
            <MinuteLog snapshots={snapshots} trades={trades} />
            <div className="stack">
              <PositionsTable positions={positions} />
              <TradesTable trades={trades} />
            </div>
          </div>
        </main>
      )}
    </div>
  );
}
