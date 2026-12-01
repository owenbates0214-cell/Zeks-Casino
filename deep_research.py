#!/usr/bin/env python3
"""Deep research pass over every watched ticker (holdings, newsletter picks, alert names, quantum, IPOs).

Pulls, per ticker, only public data with its source:
  - price and today's move (Google Finance), 1-year daily bars (Yahoo / Alpaca via indicators.py)
  - Form 4 insider trades, last 90 days: executive vs fund buys, sales, cluster size, latest buy price
  - SEC filing index, last 180 days: delisting notice, reverse split, share offerings, late filings, bankruptcy
  - SEC XBRL company facts: revenue growth, net income, cash, share-count change (dilution)
  - catalysts.json: dated events in the next 45 days (from filing text)
Then a transparent rule-based score with every reason written out. The score is a research ranking, not a
prediction or a guarantee; weights are starting guesses (handoff section 18), not calibrated.

Usage: python3 deep_research.py [TICKER ...]     (default: all watchlist tickers)
Writes docs/research/deep-research-<date>.md and .json
"""
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import catalysts
import indicators
import monitor

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "docs" / "research"
EXEC = re.compile(r"chief|ceo|cfo|coo|president|founder|chair", re.I)
FUND = re.compile(r"\b(L\.?P\.?|LLC|fund|capital|partners|management|holdings|trust|ltd)\b", re.I)


# ---------------- fundamentals from SEC company facts ----------------
REV_TAGS = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
            "RevenueFromContractWithCustomerIncludingAssessedTax", "Revenue"]


def _series(facts, tags, unit="USD", ns=("us-gaap", "ifrs-full")):
    for n in ns:
        for t in tags:
            d = (facts.get("facts", {}).get(n, {}).get(t) or {}).get("units", {}).get(unit)
            if d:
                return d
    return []


def _annual(rows):
    """Full-year values (duration ~1 year) by fiscal end date, latest filing per period."""
    out = {}
    for r in rows:
        s, e = r.get("start"), r.get("end")
        if not s or not e:
            continue
        days = (date.fromisoformat(e) - date.fromisoformat(s)).days
        if 350 <= days <= 380:
            out[e] = r["val"]
    return dict(sorted(out.items()))


def _quarters(rows):
    out = {}
    for r in rows:
        s, e = r.get("start"), r.get("end")
        if not s or not e:
            continue
        days = (date.fromisoformat(e) - date.fromisoformat(s)).days
        if 80 <= days <= 100:
            out[e] = r["val"]
    return dict(sorted(out.items()))


def _instant(rows):
    out = {}
    for r in rows:
        if r.get("end") and "start" not in r:
            out[r["end"]] = r["val"]
    return dict(sorted(out.items()))


def fundamentals(cik):
    facts = monitor.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
    if not facts:
        return {}
    f = {}
    rev = _series(facts, REV_TAGS)
    ann, qtr = _annual(rev), _quarters(rev)
    if len(ann) >= 2:
        (e0, v0), (e1, v1) = list(ann.items())[-2:]
        f["revenue_fy"], f["revenue_fy_end"] = v1, e1
        f["revenue_growth_fy"] = (v1 / v0 - 1) * 100 if v0 else None
    if qtr:
        e1, v1 = list(qtr.items())[-1]
        prior = [v for e, v in qtr.items() if 350 <= (date.fromisoformat(e1) - date.fromisoformat(e)).days <= 380]
        f["revenue_q"], f["revenue_q_end"] = v1, e1
        if prior and prior[-1]:
            f["revenue_growth_q_yoy"] = (v1 / prior[-1] - 1) * 100
    ni = _annual(_series(facts, ["NetIncomeLoss", "ProfitLoss"]))
    if ni:
        f["net_income_fy"] = list(ni.values())[-1]
    niq = _quarters(_series(facts, ["NetIncomeLoss", "ProfitLoss"]))
    if niq:
        f["net_income_q"] = list(niq.values())[-1]
    cash = _instant(_series(facts, ["CashAndCashEquivalentsAtCarryingValue", "CashAndCashEquivalents",
                                    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"]))
    if cash:
        f["cash"], f["cash_date"] = list(cash.values())[-1], list(cash)[-1]
    sh = _instant(_series(facts, ["EntityCommonStockSharesOutstanding"], unit="shares", ns=("dei",)))
    if len(sh) >= 2:
        e1, v1 = list(sh.items())[-1]
        older = [v for e, v in sh.items() if (date.fromisoformat(e1) - date.fromisoformat(e)).days >= 300]
        if older and older[-1]:
            f["shares_change_1y"] = (v1 / older[-1] - 1) * 100
        f["shares"] = v1
    return f


# ---------------- price history ----------------
def price_stats(t):
    b = indicators.bars_for(t)
    if not b or len(b["c"]) < 30:
        return {}
    c, v = b["c"], b["v"]
    last = c[-1]

    def ret(n):
        return (last / c[-n - 1] - 1) * 100 if len(c) > n and c[-n - 1] else None
    hi, lo = max(c), min(c)
    dv = sum(c[-i] * v[-i] for i in range(1, 21)) / 20
    return {"ret_1m": ret(21), "ret_3m": ret(63), "ret_1y": ret(len(c) - 1),
            "from_high": (last / hi - 1) * 100, "from_low": (last / lo - 1) * 100, "dollar_vol_20d": dv}


def close_on(t, day):
    """Daily close on (or just before) a date, from Yahoo's chart API (timestamps kept here)."""
    d = indicators._get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=6mo&interval=1d"
                             "&events=split", {"User-Agent": "Mozilla/5.0"})
    try:
        res = d["chart"]["result"][0]
        ts, cl = res["timestamp"], res["indicators"]["quote"][0]["close"]
    except (TypeError, KeyError, IndexError):
        return None
    best = None
    for x, c in zip(ts, cl):
        if c is not None and datetime.fromtimestamp(x, timezone.utc).date().isoformat() <= day:
            best = c
    # Yahoo closes are adjusted for later splits; Form 4 prices are not. Undo splits that happened after `day`
    # (LAB 1-for-35 on 2026-11-30 made a $0.64 buy look 30x off-market).
    for sp in ((res.get("events") or {}).get("splits") or {}).values():
        if best and datetime.fromtimestamp(sp["date"], timezone.utc).date().isoformat() > day:
            best = best * sp["numerator"] / sp["denominator"]
    return best


# ---------------- insiders ----------------
def insider_summary(t, cik):
    since = (date.today() - timedelta(days=90)).isoformat()
    rows = monitor.insider_activity(t, cik, since)
    buys = [r for r in rows if r["code"] == "P" and r["shares"] > 0 and r["price"] > 0]
    sells = [r for r in rows if r["code"] == "S"]
    exec_buys = [r for r in buys if EXEC.search(r["role"] or "") and not FUND.search(r["owner"])]
    fund_buys = [r for r in buys if r not in exec_buys and FUND.search(r["owner"])]
    dir_buys = [r for r in buys if r not in exec_buys and r not in fund_buys]  # individual directors, 10% owners
    s = {"buy_usd": sum(r["value"] for r in buys), "exec_buy_usd": sum(r["value"] for r in exec_buys),
         "fund_buy_usd": sum(r["value"] for r in fund_buys),
         "director_buy_usd": sum(r["value"] for r in dir_buys),
         "buyers": len({r["owner"].split(" (+")[0] for r in buys}),
         "sell_usd": sum(r["value"] for r in sells),
         "sell_usd_unplanned": sum(r["value"] for r in sells if not r["planned"])}
    if buys:
        last_day = max(r["date"] for r in buys)
        day = [r for r in buys if r["date"] == last_day]
        s["last_buy_date"] = last_day
        s["last_buy_price"] = sum(r["value"] for r in day) / sum(r["shares"] for r in day)
    return s


def _doc_text(url):
    t = monitor.get(url, as_json=False)
    t = t.decode("utf-8", "ignore") if isinstance(t, (bytes, bytearray)) else (t or "")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))


def risk_flags(cik):
    cut = (date.today() - timedelta(days=180)).isoformat()
    out = set()
    fl = monitor.filing_index(cik, 80)
    ipo_dates = [f["filed"] for f in fl if f["form"] in ("424B4", "424B1")]
    for f in fl:
        if (f["filed"] or "") < cut:
            continue
        items = {x.strip() for x in f["items"].split(",")}
        if f["form"].startswith("8-K") and "3.01" in items:
            # item 3.01 also covers a voluntary move to another exchange (QBTS left the NYSE, 2026-07-14)
            if re.search(r"voluntar\w* (to )?(withdraw|transfer|delist)", _doc_text(f["url"]), re.I):
                out.add("voluntary listing transfer (not a risk)")
            else:
                out.add("delisting notice")
        if f["form"].startswith("8-K") and {"5.03", "3.03"} <= items:
            # charter amendments filed right after an IPO are not reverse splits (ANT, SPCX)
            if not any(0 <= (date.fromisoformat(f["filed"]) - date.fromisoformat(d)).days <= 45 for d in ipo_dates):
                out.add("reverse-split charter change")
        if (f["form"] in ("S-3", "S-3/A", "F-3") or f["form"].startswith("424B") and f["form"] not in ("424B4", "424B1")
                or f["form"] in ("S-1", "S-1/A", "F-1") and not ipo_dates):
            out.add("share offering registered/priced")
        if f["form"] in ("NT 10-K", "NT 10-Q"):
            out.add("late filing")
        if f["form"].startswith("8-K") and "1.03" in items:
            out.add("bankruptcy")
        if f["form"].startswith("8-K") and "4.01" in items:
            out.add("auditor change")
    return sorted(out)


# ---------------- scoring ----------------
def score(r):
    pts, why = 0, []

    def add(n, text):
        nonlocal pts
        pts += n
        why.append(f"{'+' if n > 0 else ''}{n} {text}")
    ins, f, ps, tech = r.get("insiders", {}), r.get("fund", {}), r.get("prices", {}), r.get("tech") or {}
    now = r.get("price")
    # insiders (independent evidence: people with the most information, own money)
    if ins.get("exec_buy_usd", 0) >= 250_000:
        add(3, f"executives bought ${ins['exec_buy_usd']:,.0f} on the open market (90d)")
    elif ins.get("exec_buy_usd", 0) > 0:
        add(2, f"executives bought ${ins['exec_buy_usd']:,.0f} (90d)")
    elif ins.get("director_buy_usd", 0) >= 250_000:
        add(2, f"directors / founders bought ${ins['director_buy_usd']:,.0f} personally (90d)")
    elif ins.get("fund_buy_usd", 0) >= 1_000_000:
        add(1, f"funds/10% owners/directors bought ${ins['fund_buy_usd']:,.0f} (weaker than executives)")
    if ins.get("buyers", 0) >= 3:
        add(1, f"cluster: {ins['buyers']} different insiders bought")
    if ins.get("sell_usd_unplanned", 0) > max(1_000_000, 3 * ins.get("buy_usd", 0)):
        add(-2, f"insiders sold ${ins['sell_usd_unplanned']:,.0f} outside trading plans")
    lbp = ins.get("last_buy_price")
    mkt = r.get("close_on_last_buy")
    if lbp and mkt and abs(lbp / mkt - 1) > 0.15:
        add(-2, f"latest insider 'buy' at ${lbp:,.2f} vs market close ${mkt:,.2f} that day: off-market "
                "(private placement / negotiated deal?), not an open-market signal; verify the filing")
        lbp = None
    if lbp and now and 1 / 3 < now / lbp < 3:
        gap = (now / lbp - 1) * 100
        r["vs_last_buy"] = gap
        if gap <= 0:
            add(2, f"price is {gap:.1f}% vs the latest insider buy (at or below their price)")
        elif gap <= 5:
            add(1, f"price is {gap:+.1f}% vs the latest insider buy")
        elif gap > 20:
            add(-1, f"already {gap:+.0f}% above the latest insider buy")
    # fundamentals
    g = f.get("revenue_growth_q_yoy", f.get("revenue_growth_fy"))
    if g is not None:
        if g >= 20:
            add(1, f"revenue growth {g:+.0f}% y/y")
        elif g <= -15:
            add(-1, f"revenue shrinking {g:+.0f}% y/y")
    d = f.get("shares_change_1y")
    if "reverse-split charter change" in r.get("risks", []) or (d is not None and d < -30):
        d = None  # a reverse split makes the reported share count incomparable year over year
    if d is not None:
        if d >= 50:
            add(-3, f"share count up {d:.0f}% in a year (heavy dilution)")
        elif d >= 15:
            add(-1, f"share count up {d:.0f}% in a year (dilution)")
    if f.get("net_income_fy") is not None and f["net_income_fy"] < 0 and f.get("cash") is not None \
            and f["cash"] < abs(f["net_income_fy"]) * 0.5:
        add(-1, "losing money with less than ~6 months of losses in cash (funding risk)")
    # risk flags
    for flag, n in (("bankruptcy", -5), ("delisting notice", -3), ("late filing", -2),
                    ("share offering registered/priced", -1), ("reverse-split charter change", -1)):
        if flag in r.get("risks", []):
            add(n, flag)
    # price behaviour (one price-derived bucket only, so momentum is not double counted)
    rsi = tech.get("rsi")
    if r.get("today") is not None and r["today"] >= 15:
        add(-1, f"up {r['today']:.0f}% today: buying after the move")
    elif ps.get("ret_1m") is not None and ps["ret_1m"] >= 50:
        add(-1, f"up {ps['ret_1m']:.0f}% in a month: extended")
    elif rsi is not None and rsi < 35 and tech.get("cross_dir") == "bullish" and (tech.get("cross_days_ago") or 99) <= 5:
        add(1, f"oversold (RSI {rsi:.0f}) with a fresh bullish MACD cross")
    if ps.get("dollar_vol_20d") is not None and ps["dollar_vol_20d"] < 500_000:
        add(-1, f"thin trading (~${ps['dollar_vol_20d']:,.0f}/day): wide spreads, hard to exit")
    r["score"], r["why"] = pts, why
    if pts >= 4:
        v = "STRONG CANDIDATE"
    elif pts >= 2:
        v = "CANDIDATE (buy on dips)"
    elif pts >= 0:
        v = "NEUTRAL / HOLD"
    elif pts >= -2:
        v = "WEAK"
    else:
        v = "AVOID / TRIM"
    r["verdict"] = v
    return r


def research(t, tmap, cdb, now):
    r = {"ticker": t}
    r["price"] = monitor.price(t)
    r["today"] = monitor.CHANGES.get(t)
    r["prices"] = price_stats(t)
    r["tech"] = indicators.indicators_for(t)
    if t in tmap:
        cik, name = tmap[t]
        r["name"], r["cik"] = name, cik
        try:
            r["insiders"] = insider_summary(t, cik)
            d = r["insiders"].get("last_buy_date")
            if d:
                r["close_on_last_buy"] = close_on(t, d)
        except Exception as e:
            r["insiders"] = {"error": str(e)[:100]}
        try:
            r["fund"] = fundamentals(cik)
        except Exception as e:
            r["fund"] = {"error": str(e)[:100]}
        r["risks"] = risk_flags(cik)
    else:
        r["name"], r["risks"] = "(not an SEC filer: fund, ETF or foreign listing)", []
    cal = catalysts.calendar(cdb, now, horizon_days=45, symbols={t}, include_passed_days=0)
    r["catalysts"] = [{"window": f"{e['window_start']}..{e['window_end']}", "category": e["category"],
                       "certainty": e["certainty"], "quote": e["quote"][:200], "url": e["url"]}
                      for e in cal if e["certainty"] != "inferred"][:3]
    return score(r)


def fmt_money(x):
    if x is None:
        return "-"
    a = abs(x)
    return f"{'-' if x < 0 else ''}${a / 1e9:.1f}B" if a >= 1e9 else f"{'-' if x < 0 else ''}${a / 1e6:.1f}M" \
        if a >= 1e6 else f"{'-' if x < 0 else ''}${a:,.0f}"


def pct(x):
    return "-" if x is None else f"{x:+.0f}%"


def main():
    cfg = monitor.load_json(ROOT / "watchlist.json", {})
    tickers = [a.upper() for a in sys.argv[1:]] or cfg["tickers"]
    holdings = set(cfg.get("groups", {}).get("holdings", []))
    tmap = monitor.ticker_map()
    cdb = catalysts.load(ROOT / "catalysts.json")
    now = datetime.now(timezone.utc)
    rows = []
    for i, t in enumerate(tickers, 1):
        try:
            rows.append(research(t, tmap, cdb, now))
        except Exception as e:
            rows.append({"ticker": t, "error": f"{type(e).__name__}: {e}"[:200], "score": -99, "verdict": "ERROR",
                         "why": []})
        print(f"[{i}/{len(tickers)}] {t} {rows[-1].get('verdict')} {rows[-1].get('score')}", flush=True)
    rows.sort(key=lambda r: -r.get("score", -99))
    OUT.mkdir(parents=True, exist_ok=True)
    day = date.today().isoformat()
    (OUT / f"deep-research-{day}.json").write_text(json.dumps(rows, indent=1, default=str))
    L = [f"# Deep research: {len(rows)} tickers, {now:%Y-%m-%d %H:%M} UTC", "",
         "Rule-based ranking from public data (SEC filings, insider trades, company financials, prices). "
         "Scores are research rankings with written reasons, not predictions. ⭐ = you hold it.", "",
         "| # | Ticker | Verdict | Score | Price | Today | 1M | 1Y | vs latest insider buy | Insider buys 90d | Sells 90d | Rev growth | Dilution 1y | Risks |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n, r in enumerate(rows, 1):
        ins, f, ps = r.get("insiders", {}), r.get("fund", {}), r.get("prices", {})
        g = f.get("revenue_growth_q_yoy", f.get("revenue_growth_fy"))
        L.append(f"| {n} | {'⭐' if r['ticker'] in holdings else ''}{r['ticker']} | {r.get('verdict')} | {r.get('score')} | "
                 f"{'-' if not r.get('price') else f'${r['price']:,.4g}'} | {pct(r.get('today'))} | {pct(ps.get('ret_1m'))} | "
                 f"{pct(ps.get('ret_1y'))} | {pct(r.get('vs_last_buy'))} | {fmt_money(ins.get('buy_usd'))} | "
                 f"{fmt_money(ins.get('sell_usd'))} | {pct(g)} | {pct(f.get('shares_change_1y'))} | "
                 f"{', '.join(r.get('risks') or []) or '-'} |")
    L += ["", "## Reasons per ticker", ""]
    for r in rows:
        L.append(f"### {'⭐ ' if r['ticker'] in holdings else ''}{r['ticker']}: {r.get('name', '')} ({r.get('verdict')}, {r.get('score')})")
        for w in r.get("why", []):
            L.append(f"- {w}")
        if r.get("tech"):
            L.append(f"- technicals: {indicators.short_tag(r['tech'])}")
        for c in r.get("catalysts", []):
            L.append(f"- upcoming {c['window']} {c['category']} ({c['certainty']}): \"{c['quote']}\" [filing]({c['url']})")
        if r.get("error"):
            L.append(f"- error: {r['error']}")
        L.append("")
    (OUT / f"deep-research-{day}.md").write_text("\n".join(L))
    print(f"wrote {OUT}/deep-research-{day}.md")


if __name__ == "__main__":
    main()
