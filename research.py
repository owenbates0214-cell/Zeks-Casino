#!/usr/bin/env python3
"""Run TradingAgents research on the watchlist's top setups.

For each ticker, asks TradingAgents (github.com/owenbates0214-cell/TradingAgents) one question
built from the insider buy and the RSI/MACD/MarketPilot indicators, and saves the answer to
reports/research/<TICKER>.md.

Needs the `tradingagents` command (or TRADINGAGENTS_BIN pointing at dist/cli/main.js) and a
TAURIC_API_KEY (or a provider key; see the TradingAgents docs).

Usage:
  python3 research.py                    # the top setups from INDICATORS.md
  python3 research.py UPST GLXY          # specific tickers
  python3 research.py --time 10m UPST    # per-question time limit (default 15m)
"""
import os, shutil, subprocess, sys
from datetime import datetime
from pathlib import Path

import indicators

ROOT = Path(__file__).resolve().parent
TOP_SETUPS = ["UPST", "GLXY", "LPG", "PRE", "TEAM"]


def command():
    custom = os.environ.get("TRADINGAGENTS_BIN")
    if custom:
        return ["node", custom] if custom.endswith(".js") else [custom]
    found = shutil.which("tradingagents")
    if found:
        return [found]
    sys.exit("TradingAgents isn't installed. Install it (npm i -g @tauric/tradingagents) "
             "or set TRADINGAGENTS_BIN to its dist/cli/main.js.")


def question(ticker):
    s, m = indicators.indicators_for(ticker), indicators.marketpilot_for(ticker)
    tech = ""
    if s:
        tech += f" Technicals now: close ${s['close']:,.2f}, RSI(14) {s['rsi']:.0f}, MACD {s['trend']}"
        if s["cross_days_ago"] is not None:
            tech += f" ({s['cross_dir']} cross {s['cross_days_ago']} days ago)"
        tech += "."
    if m:
        tech += (f" Price is in a {m['trend']} vs its 20/50-day EMAs, Bollinger %B {m['bb_pct']:.2f}, "
                 f"ATR {m['atr_pct']:.1f}% of price.")
    return (f"Executives at {ticker} recently bought shares on the open market (SEC Form 4).{tech} "
            f"Give me a concise trade research brief on {ticker}: what the company does, the latest results "
            f"and guidance, recent news and filings, why insiders might be buying now, the main risks, and "
            f"whether the setup looks like a buy, a wait, or a pass, with price levels to watch.")


def main():
    args = sys.argv[1:]
    limit = "15m"
    if "--time" in args:
        i = args.index("--time")
        limit = args[i + 1]
        del args[i:i + 2]
    tickers = [a.upper() for a in args] or TOP_SETUPS
    out_dir = ROOT / "reports" / "research"
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = command()
    env = dict(os.environ)
    if env.get("HTTPS_PROXY") or env.get("https_proxy"):
        env.setdefault("NODE_USE_ENV_PROXY", "1")  # Node's fetch ignores HTTPS_PROXY without this
    for t in tickers:
        print(f"Researching {t}...", file=sys.stderr)
        r = subprocess.run(cmd + ["-p", question(t), "--limit", f"question.time={limit}"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        if r.returncode != 0:
            print(f"  {t} failed: {r.stderr.strip()[-500:]}", file=sys.stderr)
            continue
        path = out_dir / f"{t}.md"
        path.write_text(f"# {t} research — {datetime.now():%Y-%m-%d %H:%M}\n\n{r.stdout.strip()}\n", encoding="utf-8")
        print(f"  saved {path.relative_to(ROOT)}", file=sys.stderr)


if __name__ == "__main__":
    main()
