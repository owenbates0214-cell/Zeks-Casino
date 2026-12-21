import type { Position, Trade } from '../data/types';
import { fmtNum, fmtPct, fmtTime, fmtUsd, tone } from '../lib/format';

export function PositionsTable({ positions }: { positions: Position[] }) {
  const total = positions.reduce((a, p) => a + p.unrealizedPnl, 0);
  return (
    <section className="panel">
      <header className="panel-head">
        <h2>Open positions</h2>
        <span className={`mono ${tone(total)}`}>{positions.length ? fmtUsd(total, true) : ''}</span>
      </header>
      {positions.length === 0 ? (
        <p className="empty">Flat — no open positions.</p>
      ) : (
        <div className="table-wrap">
          <table className="mono">
            <thead>
              <tr>
                <th>Symbol</th>
                <th className="r">Qty</th>
                <th className="r">Avg</th>
                <th className="r">Last</th>
                <th className="r">Value</th>
                <th className="r">P&amp;L</th>
              </tr>
            </thead>
            <tbody>
              {positions.map((p) => {
                const pct = ((p.lastPrice - p.avgPrice) / p.avgPrice) * 100;
                return (
                  <tr key={p.symbol}>
                    <td className="sym">{p.symbol}</td>
                    <td className="r">{p.qty}</td>
                    <td className="r">{fmtNum(p.avgPrice)}</td>
                    <td className="r">{fmtNum(p.lastPrice)}</td>
                    <td className="r">{fmtNum(p.marketValue)}</td>
                    <td className={`r ${tone(p.unrealizedPnl)}`}>
                      {fmtUsd(p.unrealizedPnl, true)} <span className="muted">{fmtPct(pct)}</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function TradesTable({ trades }: { trades: Trade[] }) {
  const recent = trades.slice(-40).reverse();
  return (
    <section className="panel">
      <header className="panel-head">
        <h2>Recent fills</h2>
        <span className="muted mono">{trades.length} total</span>
      </header>
      {recent.length === 0 ? (
        <p className="empty">No fills yet.</p>
      ) : (
        <div className="table-wrap tall">
          <table className="mono">
            <thead>
              <tr>
                <th>Time</th>
                <th>Side</th>
                <th>Symbol</th>
                <th className="r">Qty</th>
                <th className="r">Price</th>
                <th className="r">P&amp;L</th>
              </tr>
            </thead>
            <tbody>
              {recent.map((t) => (
                <tr key={t.id}>
                  <td>{fmtTime(t.ts, true)}</td>
                  <td>
                    <span className={`chip ${t.side}`}>{t.side.toUpperCase()}</span>
                  </td>
                  <td className="sym">{t.symbol}</td>
                  <td className="r">{t.qty}</td>
                  <td className="r">{fmtNum(t.price)}</td>
                  <td className={`r ${t.realizedPnl === null ? 'muted' : tone(t.realizedPnl)}`}>
                    {t.realizedPnl === null ? '—' : fmtUsd(t.realizedPnl, true)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
