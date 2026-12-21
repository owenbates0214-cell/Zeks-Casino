const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });

export function fmtUsd(n: number, signed = false): string {
  const s = usd.format(Math.abs(n));
  if (!signed) return n < 0 ? `-${s}` : s;
  if (Math.abs(n) < 0.005) return s;
  return n > 0 ? `+${s}` : `-${s}`;
}

export function fmtPct(n: number, signed = true, digits = 2): string {
  const s = Math.abs(n).toFixed(digits) + '%';
  if (!signed) return s;
  if (Math.abs(n) < 0.5 * 10 ** -digits) return s;
  return n > 0 ? `+${s}` : `-${s}`;
}

export function fmtNum(n: number, digits = 2): string {
  return n.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtTime(iso: string | number, seconds = false): string {
  return new Date(iso).toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
    second: seconds ? '2-digit' : undefined,
    hour12: false,
  });
}

export function fmtAgo(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000));
  if (s < 60) return `${s}s ago`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${s % 60}s ago`;
  return `${Math.floor(m / 60)}h ${m % 60}m ago`;
}

/** CSS class for a signed number. */
export const tone = (n: number) => (n > 0.004 ? 'up' : n < -0.004 ? 'down' : 'flat');
