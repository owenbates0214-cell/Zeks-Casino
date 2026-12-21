import { useEffect, useRef, useState } from 'react';
import {
  ColorType,
  CrosshairMode,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from 'lightweight-charts';
import type { Snapshot } from '../data/types';
import { fmtNum, fmtPct, fmtTime, fmtUsd, tone } from '../lib/format';

type Range = '30M' | '1H' | '4H' | '1D' | 'ALL';
const RANGE_BARS: Record<Range, number> = { '30M': 30, '1H': 60, '4H': 240, '1D': 1440, ALL: Infinity };

const UP = '#22c55e';
const DOWN = '#ef4444';

/** lightweight-charts renders UTC; shift so the axis shows local time. */
const toChartTime = (iso: string) => {
  const ms = Date.parse(iso);
  return (ms / 1000 - new Date(ms).getTimezoneOffset() * 60) as UTCTimestamp;
};

interface Props {
  snapshots: Snapshot[];
  startingEquity: number;
}

export function EquityChart({ snapshots, startingEquity }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const equityRef = useRef<ISeriesApi<'Baseline'> | null>(null);
  const pnlRef = useRef<ISeriesApi<'Histogram'> | null>(null);
  const loaded = useRef({ len: 0, first: '' });
  const timeIndex = useRef(new Map<number, number>());
  const snapsRef = useRef(snapshots);
  snapsRef.current = snapshots;

  const [range, setRange] = useState<Range>('4H');
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  // Create the chart once.
  useEffect(() => {
    const chart = createChart(host.current!, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: 'transparent' },
        textColor: '#8b93a7',
        fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
        fontSize: 11,
      },
      grid: { vertLines: { color: '#161b26' }, horzLines: { color: '#161b26' } },
      rightPriceScale: { borderColor: '#232a3a' },
      timeScale: { borderColor: '#232a3a', timeVisible: true, secondsVisible: false, rightOffset: 4 },
      crosshair: { mode: CrosshairMode.Normal },
      handleScale: { axisPressedMouseMove: { time: true, price: false } },
    });

    const equity = chart.addBaselineSeries({
      baseValue: { type: 'price', price: startingEquity },
      topLineColor: UP,
      topFillColor1: 'rgba(34,197,94,0.25)',
      topFillColor2: 'rgba(34,197,94,0.02)',
      bottomLineColor: DOWN,
      bottomFillColor1: 'rgba(239,68,68,0.02)',
      bottomFillColor2: 'rgba(239,68,68,0.25)',
      lineWidth: 2,
      priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
    });
    equity.priceScale().applyOptions({ scaleMargins: { top: 0.08, bottom: 0.3 } });

    const pnl = chart.addHistogramSeries({
      priceScaleId: 'pnl',
      priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
      priceLineVisible: false,
      lastValueVisible: false,
    });
    chart.priceScale('pnl').applyOptions({ scaleMargins: { top: 0.76, bottom: 0 } });

    chart.subscribeCrosshairMove((p) => {
      if (!p.time || !p.point) return setHoverIdx(null);
      setHoverIdx(timeIndex.current.get(p.time as number) ?? null);
    });

    chartRef.current = chart;
    equityRef.current = equity;
    pnlRef.current = pnl;
    return () => {
      chart.remove();
      chartRef.current = null;
      loaded.current = { len: 0, first: '' };
      timeIndex.current.clear();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    equityRef.current?.applyOptions({ baseValue: { type: 'price', price: startingEquity } });
  }, [startingEquity]);

  function applyRange(r: Range, n: number) {
    const ts = chartRef.current?.timeScale();
    if (!ts || n === 0) return;
    if (!Number.isFinite(RANGE_BARS[r]) || n <= RANGE_BARS[r]) ts.fitContent();
    else ts.setVisibleLogicalRange({ from: n - RANGE_BARS[r], to: n - 1 + 4 });
  }

  // Push data: append incrementally when possible so zoom/pan is preserved.
  useEffect(() => {
    const equity = equityRef.current;
    const pnl = pnlRef.current;
    if (!equity || !pnl) return;
    const n = snapshots.length;
    const first = snapshots[0]?.ts ?? '';

    const point = (i: number) => ({ time: toChartTime(snapshots[i].ts), value: snapshots[i].equity });
    const bar = (i: number) => {
      const d = i === 0 ? 0 : snapshots[i].equity - snapshots[i - 1].equity;
      return {
        time: toChartTime(snapshots[i].ts),
        value: d,
        color: d >= 0 ? 'rgba(34,197,94,0.55)' : 'rgba(239,68,68,0.55)',
      };
    };

    const prev = loaded.current;
    const canAppend = prev.len > 0 && prev.first === first && n >= prev.len;
    try {
      if (canAppend) {
        for (let i = prev.len; i < n; i++) {
          equity.update(point(i));
          pnl.update(bar(i));
        }
      } else {
        throw new Error('full reload');
      }
    } catch {
      equity.setData(snapshots.map((_, i) => point(i)));
      pnl.setData(snapshots.map((_, i) => bar(i)));
      applyRange(range, n);
    }

    for (let i = canAppend ? prev.len : 0; i < n; i++) timeIndex.current.set(point(i).time, i);
    loaded.current = { len: n, first };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshots]);

  useEffect(() => applyRange(range, snapsRef.current.length), [range]);

  // Legend: hovered minute, or the latest one.
  const idx = hoverIdx ?? snapshots.length - 1;
  const s = snapshots[idx];
  const prevS = idx > 0 ? snapshots[idx - 1] : undefined;
  const delta = s && prevS ? s.equity - prevS.equity : 0;
  const deltaPct = s && prevS ? (delta / prevS.equity) * 100 : 0;

  return (
    <section className="panel chart-panel">
      <header className="panel-head">
        <div>
          <h2>Equity · per minute</h2>
          {s && (
            <div className="legend mono">
              <span className="legend-time">{hoverIdx === null ? 'Latest' : 'At'} {fmtTime(s.ts)}</span>
              <span>Equity <b>{fmtUsd(s.equity)}</b></span>
              <span className={tone(delta)}>
                Min Δ <b>{fmtUsd(delta, true)}</b> ({fmtPct(deltaPct, true, 3)})
              </span>
              <span className={tone(s.realizedPnl)}>Realized <b>{fmtUsd(s.realizedPnl, true)}</b></span>
              <span className={tone(s.unrealizedPnl)}>Open <b>{fmtUsd(s.unrealizedPnl, true)}</b></span>
              <span className="muted">Cash {fmtNum(s.cash)}</span>
            </div>
          )}
        </div>
        <div className="seg" role="group" aria-label="Chart range">
          {(Object.keys(RANGE_BARS) as Range[]).map((r) => (
            <button key={r} className={r === range ? 'on' : ''} onClick={() => setRange(r)}>
              {r}
            </button>
          ))}
        </div>
      </header>
      <div ref={host} className="chart-host" />
      <p className="chart-note">
        Line: account equity (green above starting equity, red below). Bars: P&amp;L for each minute.
      </p>
    </section>
  );
}
