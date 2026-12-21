import { useMemo, useState } from 'react';
import type { Snapshot, Trade } from '../data/types';
import { tradesByMinute } from '../lib/metrics';
import { fmtNum, fmtPct, fmtTime, fmtUsd, tone } from '../lib/format';

const SIZES = [30, 60, 240] as const;

export function MinuteLog({ snapshots, trades }: { snapshots: Snapshot[]; trades: Trade[] }) {
  const [size, setSize] = useState<(typeof SIZES)[number]>(30);
  const buckets = useMemo(() => tradesByMinute(trades), [trades]);

  const rows = useMemo(() => {
    const out = [];
    const end = snapshots.length - 1;
    for (let i = end; i >= Math.max(0, end - size + 1); i--) {
      const s = snapshots[i];
      const p = snapshots[i - 1];
      const d = p ? s.equity - p.equity : 0;
      const fills = buckets.get(Date.parse(s.ts)) ?? [];
      out.push({ s, d, dPct: p ? (d / p.equity) * 100 : 0, fills });
    }
    return out;
  }, [snapshots, buckets, size]);

  return (
    <section className="panel">
      <header className="panel-head">
        <h2>Minute log</h2>
        <div className="seg" role="group" aria-label="Rows">
          {SIZES.map((n) => (
            <button key={n} className={n === size ? 'on' : ''} onClick={() => setSize(n)}>
              {n}m
            </button>
          ))}
        </div>
      </header>
      <div className="table-wrap tall">
        <table className="mono">
          <thead>
            <tr>
              <th>Time</th>
              <th className="r">Equity</th>
              <th className="r">Δ $</th>
              <th className="r">Δ %</th>
              <th className="r">Realized</th>
              <th className="r">Open P&amp;L</th>
              <th>Fills</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ s, d, dPct, fills }) => (
              <tr key={s.ts}>
                <td>{fmtTime(s.ts)}</td>
                <td className="r">{fmtNum(s.equity)}</td>
                <td className={`r ${tone(d)}`}>{fmtUsd(d, true)}</td>
                <td className={`r ${tone(d)}`}>{fmtPct(dPct, true, 3)}</td>
                <td className={`r ${tone(s.realizedPnl)}`}>{fmtUsd(s.realizedPnl, true)}</td>
                <td className={`r ${tone(s.unrealizedPnl)}`}>{fmtUsd(s.unrealizedPnl, true)}</td>
                <td className="fills">
                  {fills.map((f) => (
                    <span key={f.id} className={`chip ${f.side}`} title={`${f.side} ${f.qty} @ ${f.price}`}>
                      {f.side === 'buy' ? 'B' : 'S'} {f.symbol}
                    </span>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
