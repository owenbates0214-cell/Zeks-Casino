import { useEffect, useState } from 'react';
import type { BotStatus, DataSource, Snapshot } from '../data/types';
import type { MockSource } from '../data/mockSource';
import { fmtAgo, fmtTime } from '../lib/format';

interface Props {
  source: DataSource;
  status: BotStatus | null;
  lastSnapshot?: Snapshot;
  lastFetch: number | null;
  error: string | null;
}

const SPEEDS = [1, 10, 60];
const STALE_MS = 2.5 * 60_000;

export function Header({ source, status, lastSnapshot, lastFetch, error }: Props) {
  const [now, setNow] = useState(Date.now());
  const [speed, setSpeed] = useState(source.kind === 'mock' ? (source as MockSource).speed : 1);
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const isMock = source.kind === 'mock';
  const sinceSnap = lastSnapshot ? now - Date.parse(lastSnapshot.ts) : null;
  const stale = !isMock && sinceSnap !== null && sinceSnap > STALE_MS;
  const state = error ? 'error' : stale ? 'stale' : (status?.state ?? 'loading');

  return (
    <header className="topbar">
      <div className="brand">
        <span className="logo" aria-hidden>
          ♠
        </span>
        <div>
          <h1>Zek's Casino</h1>
          <p className="muted">Bot performance</p>
        </div>
      </div>

      <div className="status-row">
        <span className={`pill state-${state}`}>
          <i className="dot" />
          {state}
        </span>
        {status && <span className={`pill mode-${status.mode}`}>{status.mode}</span>}
        <span className={`pill ${isMock ? 'mock' : 'live-src'}`}>{isMock ? 'simulated data' : 'bot API'}</span>

        {isMock && (
          <div className="seg small" role="group" aria-label="Simulation speed">
            {SPEEDS.map((s) => (
              <button
                key={s}
                className={s === speed ? 'on' : ''}
                onClick={() => {
                  (source as MockSource).setSpeed(s);
                  setSpeed(s);
                }}
                title={s === 1 ? 'Real time' : `${s}× faster than real time`}
              >
                {s}×
              </button>
            ))}
          </div>
        )}

        <span className="muted mono meta">
          {lastSnapshot ? `Last minute ${fmtTime(lastSnapshot.ts)}` : 'Waiting for data…'}
          {lastFetch ? ` · polled ${fmtAgo(now - lastFetch)}` : ''}
        </span>
      </div>

      {(error || stale) && (
        <div className="banner">
          {error
            ? `Can't reach the bot API: ${error}`
            : `No new minute data for ${fmtAgo(sinceSnap!).replace(' ago', '')} — the bot may be down.`}
        </div>
      )}
    </header>
  );
}
