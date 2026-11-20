import type { Metrics } from '../lib/metrics';
import { fmtPct, fmtUsd, tone } from '../lib/format';

interface Card {
  label: string;
  value: string;
  sub?: string;
  tone?: string;
}

export function StatCards({ m }: { m: Metrics }) {
  const cards: Card[] = [
    { label: 'Equity', value: fmtUsd(m.equity), sub: `Start ${fmtUsd(m.startingEquity)}` },
    { label: 'Last minute', value: fmtUsd(m.lastMinutePnl, true), sub: fmtPct(m.lastMinutePct, true, 3), tone: tone(m.lastMinutePnl) },
    { label: 'Today', value: fmtUsd(m.dayPnl, true), sub: fmtPct(m.dayPnlPct), tone: tone(m.dayPnl) },
    { label: 'Since start', value: fmtUsd(m.totalPnl, true), sub: fmtPct(m.totalPnlPct), tone: tone(m.totalPnl) },
    {
      label: 'Realized / Open',
      value: fmtUsd(m.realizedPnl, true),
      sub: `Open ${fmtUsd(m.unrealizedPnl, true)}`,
      tone: tone(m.realizedPnl),
    },
    {
      label: 'Max drawdown',
      value: fmtPct(-m.maxDrawdownPct),
      sub: `${fmtUsd(-m.maxDrawdown)} · now ${fmtPct(-m.currentDrawdownPct)}`,
      tone: m.maxDrawdown > 0 ? 'down' : 'flat',
    },
    {
      label: 'Win rate',
      value: m.closedTrades ? fmtPct(m.winRate, false, 1) : '—',
      sub: `${m.closedTrades} closed · avg ${fmtUsd(m.avgWin, true)} / ${fmtUsd(m.avgLoss, true)}`,
    },
    {
      label: 'Minutes',
      value: `${fmtPct(m.greenMinutesPct, false, 0)} green`,
      sub: `Best ${fmtUsd(m.bestMinute, true)} · worst ${fmtUsd(m.worstMinute, true)}`,
    },
  ];

  return (
    <div className="stats">
      {cards.map((c) => (
        <div className="stat" key={c.label}>
          <div className="stat-label">{c.label}</div>
          <div className={`stat-value mono ${c.tone ?? ''}`}>{c.value}</div>
          {c.sub && <div className="stat-sub mono">{c.sub}</div>}
        </div>
      ))}
    </div>
  );
}
