#!/usr/bin/env python3
"""RSI and MACD from daily closes. Standard library only.

  RSI(14)         Wilder's smoothing. >70 overbought, <30 oversold.
  MACD(12,26,9)   MACD line = EMA12 - EMA26, signal = EMA9 of the MACD line,
                  histogram = MACD - signal. A cross of MACD above signal is bullish.

Price history comes from Alpaca's market-data API when APCA_API_KEY_ID and
APCA_API_SECRET_KEY are set, otherwise from Yahoo Finance's chart endpoint.

The second half of this file ports the indicators from Jonathan's MarketPilot
(jjack26/Stocks, service/marketpilot/strategies/panel.py) to daily bars, using
the same formulas: SMA/EMA, z-score, ATR, Bollinger Bands (and squeeze),
Kaufman efficiency ratio, realized volatility, Donchian channel, relative
volume, OBV, rolling VWAP, NR7, ATR compression, and his five-vote ensemble
(strategy 93). MarketPilot runs them on 1- and 5-minute bars; here they run on
daily bars, so the windows mean days, not minutes.

Usage:
  python3 indicators.py UPST GLXY LPG          # RSI / MACD table
  python3 indicators.py --all UPST GLXY LPG    # plus Jonathan's indicators
"""
import json, os, sys, time, urllib.parse, urllib.request
from datetime import date, timedelta

HISTORY = {}


# ---------------- math ----------------
def ema(values, period):
    """EMA seeded with the simple average of the first `period` values.
    Returns a list the same length as `values`, None until it has enough data."""
    out = [None] * len(values)
    if len(values) < period:
        return out
    k = 2 / (period + 1)
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(closes, period=14):
    """Wilder's RSI. Returns a list the same length as `closes`, None until warmed up."""
    out = [None] * len(closes)
    if len(closes) <= period:
        return out
    gains = losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    avg_g, avg_l = gains / period, losses / period

    def val(g, l):
        if l == 0:
            return 100.0 if g > 0 else 50.0
        return 100 - 100 / (1 + g / l)

    out[period] = val(avg_g, avg_l)
    for i in range(period + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        avg_g = (avg_g * (period - 1) + max(d, 0)) / period
        avg_l = (avg_l * (period - 1) + max(-d, 0)) / period
        out[i] = val(avg_g, avg_l)
    return out


def macd(closes, fast=12, slow=26, signal=9):
    """Returns (macd_line, signal_line, histogram), each the same length as `closes`."""
    ef, es = ema(closes, fast), ema(closes, slow)
    line = [f - s if f is not None and s is not None else None for f, s in zip(ef, es)]
    start = next((i for i, v in enumerate(line) if v is not None), len(line))
    sig_part = ema([v for v in line[start:]], signal)
    sig = [None] * start + sig_part
    hist = [m - s if m is not None and s is not None else None for m, s in zip(line, sig)]
    return line, sig, hist


def summarize(closes):
    """Latest RSI/MACD values plus a plain-English read. None if not enough history."""
    if len(closes) < 35:  # 26 for the slow EMA + 9 for the signal line
        return None
    r = rsi(closes)
    line, sig, hist = macd(closes)
    h_now, h_prev = hist[-1], hist[-2]
    if h_prev is not None and h_prev <= 0 < h_now:
        cross = "bullish cross"
    elif h_prev is not None and h_prev >= 0 > h_now:
        cross = "bearish cross"
    else:
        cross = None
    # most recent crossover within the last 10 bars
    days_since = cross_dir = None
    for back in range(1, min(11, len(hist) - 1)):
        a, b = hist[-back - 1], hist[-back]
        if a is not None and b is not None and (a <= 0 < b or a >= 0 > b):
            days_since, cross_dir = back - 1, "bullish" if b > 0 else "bearish"
            break
    rv = r[-1]
    rsi_read = "overbought" if rv >= 70 else "oversold" if rv <= 30 else "neutral"
    return {
        "close": closes[-1], "rsi": rv, "rsi_read": rsi_read,
        "macd": line[-1], "signal": sig[-1], "hist": h_now,
        "trend": "bullish" if h_now > 0 else "bearish",
        "momentum": "rising" if h_prev is not None and h_now > h_prev else "falling",
        "cross": cross, "cross_days_ago": days_since, "cross_dir": cross_dir,
    }


def short_tag(s):
    """Compact one-line read for report lines, e.g. 'RSI 41 · MACD bullish (cross 2d ago)'."""
    if not s:
        return ""
    t = f"RSI {s['rsi']:.0f}"
    if s["rsi_read"] != "neutral":
        t += f" {s['rsi_read']}"
    t += f" · MACD {s['trend']}"
    if s["cross_days_ago"] is not None:
        when = "today" if s["cross_days_ago"] == 0 else f"{s['cross_days_ago']}d ago"
        t += f" ({s['cross_dir']} cross {when})"
    return t


# ---------------- Jonathan's MarketPilot indicators (daily bars) ----------------
def sma(xs, n):
    out, run = [None] * len(xs), 0.0
    for i, x in enumerate(xs):
        run += x
        if i >= n:
            run -= xs[i - n]
        if i >= n - 1:
            out[i] = run / n
    return out


def ema_pd(xs, n):
    """pandas ewm(span=n, adjust=False, min_periods=n), as MarketPilot computes its EMAs."""
    out, k, prev = [None] * len(xs), 2 / (n + 1), None
    for i, x in enumerate(xs):
        prev = x if prev is None else x * k + prev * (1 - k)
        if i >= n - 1:
            out[i] = prev
    return out


def stdev(xs, n):
    """Rolling sample standard deviation (pandas .rolling(n).std())."""
    out = [None] * len(xs)
    for i in range(n - 1, len(xs)):
        w = xs[i - n + 1:i + 1]
        m = sum(w) / n
        out[i] = (sum((x - m) ** 2 for x in w) / (n - 1)) ** 0.5
    return out


def zscore(xs, n):
    m, sd = sma(xs, n), stdev(xs, n)
    return [(x - a) / b if a is not None and b else None for x, a, b in zip(xs, m, sd)]


def true_range(h, l, c):
    return [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]


def atr(h, l, c, n):
    """Simple average of true range, as in MarketPilot (not Wilder's smoothing)."""
    return sma(true_range(h, l, c), n)


def bollinger(xs, n=20, k=2.0):
    m, sd = sma(xs, n), stdev(xs, n)
    lo = [a - k * b if a is not None else None for a, b in zip(m, sd)]
    up = [a + k * b if a is not None else None for a, b in zip(m, sd)]
    return lo, m, up


def efficiency(xs, n):
    """Kaufman efficiency ratio: |net move| / sum of |daily moves| over n days. 1 = straight line, ~0 = chop."""
    out = [None] * len(xs)
    for i in range(n, len(xs)):
        path = sum(abs(xs[j] - xs[j - 1]) for j in range(i - n + 1, i + 1))
        out[i] = abs(xs[i] - xs[i - n]) / path if path else None
    return out


def realized_vol(xs, n):
    rets = [None] + [xs[i] / xs[i - 1] - 1 for i in range(1, len(xs))]
    out = [None] * len(xs)
    for i in range(n, len(xs)):
        w = rets[i - n + 1:i + 1]
        m = sum(w) / n
        out[i] = (sum((r - m) ** 2 for r in w) / (n - 1)) ** 0.5
    return out


def obv(c, v):
    out = [0.0]
    for i in range(1, len(c)):
        out.append(out[-1] + (v[i] if c[i] > c[i - 1] else -v[i] if c[i] < c[i - 1] else 0))
    return out


def rolling_vwap(h, l, c, v, n=20):
    """Volume-weighted typical price over the last n days. MarketPilot resets VWAP each session; on daily bars a
    rolling window is the closest equivalent."""
    tp = [(a + b + d) / 3 for a, b, d in zip(h, l, c)]
    out = [None] * len(c)
    for i in range(n - 1, len(c)):
        vv = sum(v[i - n + 1:i + 1])
        out[i] = sum(tp[j] * v[j] for j in range(i - n + 1, i + 1)) / vv if vv else None
    return out


def rsi_pd(xs, n=14):
    """RSI the way MarketPilot computes it (pandas ewm alpha=1/n, adjust=False)."""
    out, up, dn = [None] * len(xs), None, None
    a = 1 / n
    for i in range(1, len(xs)):
        d = xs[i] - xs[i - 1]
        g, l_ = max(d, 0), max(-d, 0)
        up = g if up is None else g * a + up * (1 - a)
        dn = l_ if dn is None else l_ * a + dn * (1 - a)
        if i >= n:
            out[i] = 100 - 100 / (1 + up / dn) if dn else (100.0 if up else None)
    return out


def marketpilot(bars):
    """Latest value of each MarketPilot indicator plus which of his setups are firing today.
    bars: {"o","h","l","c","v"} lists, oldest first."""
    o, h, l, c, v = bars["o"], bars["h"], bars["l"], bars["c"], bars["v"]
    if len(c) < 120:
        return None
    last = len(c) - 1
    e9, e20, e50 = ema_pd(c, 9)[-1], ema_pd(c, 20)[-1], ema_pd(c, 50)[-1]
    lo, mid, up = bollinger(c, 20, 2.0)
    width = [(u - lw) / m if m else None for lw, m, u in zip(lo, mid, up)]
    w_recent = [w for w in width[-100:] if w is not None]
    atr14, atr6, atr30 = atr(h, l, c, 14), atr(h, l, c, 6), atr(h, l, c, 30)
    z20 = zscore(c, 20)[-1]
    er20 = efficiency(c, 20)[-1]
    rv20 = realized_vol(c, 20)[-1]
    don_hi, don_lo = max(h[-21:-1]), min(l[-21:-1])
    relvol = v[-1] / (sum(v[-21:-1]) / 20) if sum(v[-21:-1]) else None
    ob = obv(c, v)
    vwap20 = rolling_vwap(h, l, c, v, 20)[-1]
    r = rsi_pd(c, 14)
    line = [a - b for a, b in zip(ema_pd(c, 12), ema_pd(c, 26)) if a is not None and b is not None]
    hist = [a - b for a, b in zip(line[-len(ema_pd(line, 9)):], ema_pd(line, 9)) if b is not None]
    ranges = [hh - ll for hh, ll in zip(h, l)]

    sig = []  # Jonathan's setups, adapted to daily bars (his bot number in brackets)
    if r[-2] is not None and r[-2] < 30 and c[-1] > o[-1] and c[-1] > c[-2]:
        sig.append("RSI oversold bounce [21]")
    if r[-2] is not None and r[-2] > 75 and c[-1] < o[-1] and c[-1] < c[-2]:
        sig.append("RSI overbought, turning down [22]")
    if c[-2] < lo[-2] and c[-1] > lo[-1]:
        sig.append("Bollinger lower-band bounce [24]")
    if c[-2] > up[-2] and c[-1] < up[-1]:
        sig.append("Bollinger upper-band fade [25]")
    if w_recent and width[-2] is not None and width[-2] <= min(w_recent) * 1.0001 and c[-1] > up[-1]:
        sig.append("Bollinger squeeze breakout [12]")
    if c[-1] > don_hi:
        sig.append("20-day Donchian breakout [13]")
    if z20 is not None and zscore(c, 20)[-2] is not None and zscore(c, 20)[-2] < -2 and c[-1] > c[-2]:
        sig.append("z-score reversion (< -2, turning up) [27]")
    if atr6[-2] and atr30[-2] and atr6[-2] / atr30[-2] < 0.6 and c[-1] > max(h[-7:-1]):
        sig.append("volatility compression breakout [16]")
    if ranges[-2] == min(ranges[-8:-1]) and h[-2] <= h[-3] and l[-2] >= l[-3] and c[-1] > h[-2]:
        sig.append("NR7 breakout [47]")
    if c[-1] > e20 > e50 and c[-1] > c[-2]:
        pass  # trend context only, reported below
    if max(ob[-20:]) == ob[-1] and vwap20 and c[-1] > vwap20:
        sig.append("OBV at 20-day high above VWAP [49]")

    votes = {"above 20d VWAP": bool(vwap20 and c[-1] > vwap20), "EMA9 > EMA20": e9 > e20,
             "MACD hist > 0": bool(hist and hist[-1] > 0), "RSI 50-70": r[-1] is not None and 50 <= r[-1] <= 70,
             "rel. volume >= 1.2": bool(relvol and relvol >= 1.2)}
    score = sum(votes.values())
    if score >= 4:
        sig.append(f"ensemble {score}/5 bullish [93]")

    trend = ("uptrend" if c[-1] > e20 > e50 else "downtrend" if c[-1] < e20 < e50 else "mixed")
    return {
        "close": c[-1], "ema9": e9, "ema20": e20, "ema50": e50, "sma50": sma(c, 50)[-1], "trend": trend,
        "bb_lower": lo[-1], "bb_mid": mid[-1], "bb_upper": up[-1],
        "bb_pct": (c[-1] - lo[-1]) / (up[-1] - lo[-1]) if up[-1] != lo[-1] else None,
        "atr14": atr14[-1], "atr_pct": atr14[-1] / c[-1] * 100, "zscore20": z20, "efficiency20": er20,
        "vol20_ann": rv20 * 252 ** 0.5 * 100 if rv20 else None, "donchian_hi": don_hi, "donchian_lo": don_lo,
        "relvol": relvol, "vwap20": vwap20, "obv_20d_high": max(ob[-20:]) == ob[-1],
        "ensemble": score, "votes": votes, "signals": sig,
    }


# ---------------- price history ----------------
DEAD_HOSTS = set()  # hosts that refused a connection this run (e.g. blocked by a proxy): skip, don't retry per ticker


def _get_json(url, headers):
    host = urllib.parse.urlparse(url).netloc
    if host in DEAD_HOSTS:
        return None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404, 422):
                return None
            time.sleep(2 ** attempt)
        except (urllib.error.URLError, ConnectionError) as e:
            # Connection refused / tunnel blocked: the host is unreachable from here, so retrying 3x for each of
            # ~90 tickers cost ~10 minutes per run (2026-11-30). Mark it dead for this run.
            DEAD_HOSTS.add(host)
            return None
        except Exception:
            time.sleep(2 ** attempt)
    return None


def _alpaca_bars(ticker, days):
    key, secret = os.environ.get("APCA_API_KEY_ID"), os.environ.get("APCA_API_SECRET_KEY")
    if not key or not secret:
        return None
    q = urllib.parse.urlencode({"timeframe": "1Day", "start": (date.today() - timedelta(days=days)).isoformat(),
                                "limit": 10000, "adjustment": "split",
                                "feed": os.environ.get("APCA_DATA_FEED", "iex")})
    d = _get_json(f"https://data.alpaca.markets/v2/stocks/{urllib.parse.quote(ticker)}/bars?{q}",
                  {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
    bars = (d or {}).get("bars") or []
    if not bars:
        return None
    return {k: [b[k] for b in bars] for k in "ohlcv"}


def _yahoo_bars(ticker, days):
    rng = "1y" if days <= 366 else "2y"
    d = _get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}"
                  f"?range={rng}&interval=1d", {"User-Agent": "Mozilla/5.0"})
    try:
        q = d["chart"]["result"][0]["indicators"]["quote"][0]
        rows = [r for r in zip(q["open"], q["high"], q["low"], q["close"], q["volume"]) if None not in r]
    except (TypeError, KeyError, IndexError):
        return None
    if not rows:
        return None
    return {k: [r[i] for r in rows] for i, k in enumerate("ohlcv")}


def bars_for(ticker, days=365):
    """Daily OHLCV bars, oldest first, or None if no source answered."""
    if ticker not in HISTORY:
        HISTORY[ticker] = _alpaca_bars(ticker, days) or _yahoo_bars(ticker, days)
    return HISTORY[ticker]


def history(ticker, days=365):
    """Daily closes, oldest first, or None."""
    b = bars_for(ticker, days)
    return b["c"] if b else None


def indicators_for(ticker):
    closes = history(ticker)
    return summarize(closes) if closes else None


def marketpilot_for(ticker):
    b = bars_for(ticker)
    return marketpilot(b) if b else None


def table(tickers):
    rows = ["| Ticker | Close | RSI(14) | MACD | Signal | Hist | Read |",
            "|---|---|---|---|---|---|---|"]
    missing = []
    for t in tickers:
        s = indicators_for(t)
        if not s:
            missing.append(t)
            continue
        read = f"{s['rsi_read']}, MACD {s['trend']} & {s['momentum']}"
        if s["cross_days_ago"] is not None:
            when = "today" if s["cross_days_ago"] == 0 else f"{s['cross_days_ago']}d ago"
            read += f", {s['cross_dir']} cross {when}"
        rows.append(f"| **{t}** | ${s['close']:,.2f} | {s['rsi']:.1f} | {s['macd']:+.3f} | "
                    f"{s['signal']:+.3f} | {s['hist']:+.3f} | {read} |")
    return rows, missing


def marketpilot_table(tickers):
    rows = ["| Ticker | Trend (EMA20/50) | Bollinger %B | ATR % | z(20) | Efficiency | Vol (ann.) | Rel. vol | Ensemble | Setups firing |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    missing = []
    f = lambda x, fmt: format(x, fmt) if x is not None else "-"
    for t in tickers:
        m = marketpilot_for(t)
        if not m:
            missing.append(t)
            continue
        rows.append(f"| **{t}** | {m['trend']} | {f(m['bb_pct'], '.2f')} | {f(m['atr_pct'], '.1f')}% | "
                    f"{f(m['zscore20'], '+.2f')} | {f(m['efficiency20'], '.2f')} | {f(m['vol20_ann'], '.0f')}% | "
                    f"{f(m['relvol'], '.2f')}x | {m['ensemble']}/5 | {', '.join(m['signals']) or '-'} |")
    return rows, missing


if __name__ == "__main__":
    args = sys.argv[1:]
    full = "--all" in args
    syms = [a.upper() for a in args if not a.startswith("--")]
    if not syms:
        sys.exit("usage: python3 indicators.py [--all] TICKER [TICKER ...]")
    rows, missing = table(syms)
    print("\n".join(rows))
    if full:
        rows, _ = marketpilot_table(syms)
        print("\nMarketPilot indicators (Jonathan's, on daily bars):\n" + "\n".join(rows))
    if missing:
        print(f"\nNo price history for: {', '.join(missing)}")
