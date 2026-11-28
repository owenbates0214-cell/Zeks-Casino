#!/usr/bin/env python3
"""RSI and MACD from daily closes. Standard library only.

  RSI(14)         Wilder's smoothing. >70 overbought, <30 oversold.
  MACD(12,26,9)   MACD line = EMA12 - EMA26, signal = EMA9 of the MACD line,
                  histogram = MACD - signal. A cross of MACD above signal is bullish.

Price history comes from Alpaca's market-data API when APCA_API_KEY_ID and
APCA_API_SECRET_KEY are set, otherwise from Yahoo Finance's chart endpoint.

Usage:
  python3 indicators.py UPST GLXY LPG     # print a table for these tickers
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


# ---------------- price history ----------------
def _get_json(url, headers):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404, 422):
                return None
            time.sleep(2 ** attempt)
        except Exception:
            time.sleep(2 ** attempt)
    return None


def _alpaca_closes(ticker, days):
    key, secret = os.environ.get("APCA_API_KEY_ID"), os.environ.get("APCA_API_SECRET_KEY")
    if not key or not secret:
        return None
    q = urllib.parse.urlencode({"timeframe": "1Day", "start": (date.today() - timedelta(days=days)).isoformat(),
                                "limit": 10000, "adjustment": "split",
                                "feed": os.environ.get("APCA_DATA_FEED", "iex")})
    d = _get_json(f"https://data.alpaca.markets/v2/stocks/{urllib.parse.quote(ticker)}/bars?{q}",
                  {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
    bars = (d or {}).get("bars") or []
    return [b["c"] for b in bars] or None


def _yahoo_closes(ticker, days):
    rng = "1y" if days <= 366 else "2y"
    d = _get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}"
                  f"?range={rng}&interval=1d", {"User-Agent": "Mozilla/5.0"})
    try:
        res = d["chart"]["result"][0]
        closes = res["indicators"]["quote"][0]["close"]
    except (TypeError, KeyError, IndexError):
        return None
    return [c for c in closes if c is not None] or None


def history(ticker, days=365):
    """Daily closes, oldest first, or None if no source answered."""
    if ticker not in HISTORY:
        HISTORY[ticker] = _alpaca_closes(ticker, days) or _yahoo_closes(ticker, days)
    return HISTORY[ticker]


def indicators_for(ticker):
    closes = history(ticker)
    return summarize(closes) if closes else None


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


if __name__ == "__main__":
    syms = [a.upper() for a in sys.argv[1:]]
    if not syms:
        sys.exit("usage: python3 indicators.py TICKER [TICKER ...]")
    rows, missing = table(syms)
    print("\n".join(rows))
    if missing:
        print(f"\nNo price history for: {', '.join(missing)}")
