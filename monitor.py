#!/usr/bin/env python3
"""Watchlist monitor: SEC Form 4 insider trades + FDA 510(k) clearances.

Both sources are public:
  - SEC EDGAR Form 4 (insiders must file within 2 business days of a trade)
  - openFDA 510(k) database (FDA updates it roughly weekly)

Usage:
  python3 monitor.py              # report on everything in the lookback window
  python3 monitor.py --new-only   # only items not seen on a previous run
Config: watchlist.json   State: state.json   Report: reports/latest.md
"""
import argparse, json, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
import indicators
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UA = "ZeksCasino-watchlist-monitor admin@example.com"  # SEC requires a UA with contact info
CODES = {"P": "BUY (open market)", "S": "SELL (open market)", "A": "grant/award",
         "M": "option exercise", "F": "tax withholding", "G": "gift"}
SIC = {}
HEALTH_SIC = {"2833", "2834", "2835", "2836", "3826", "3841", "3842", "3843", "3844", "3845",
              "3851", "5047", "5122", "8071", "8731"}
SUFFIXES = r"\b(inc|corp|corporation|co|company|ltd|plc|holdings|group|n\.?v|s\.?a|lp|llc)\b\.?"


def get(url, as_json=True):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            time.sleep(0.15)  # stay well under SEC's 10 req/s
            return json.loads(data) if as_json else data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 ** attempt)
        except Exception:
            time.sleep(2 ** attempt)
    return None


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


# ---------------- Prices (Google Finance) ----------------
PRICES = {}


def price(ticker):
    """Latest price from Google Finance, or None."""
    if ticker in PRICES:
        return PRICES[ticker]
    PRICES[ticker] = None
    for ex in ("NASDAQ", "NYSE", "NYSEAMERICAN", "NYSEARCA", "OTCMKTS"):
        try:
            req = urllib.request.Request(f"https://www.google.com/finance/quote/{ticker}:{ex}",
                                         headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US"})
            html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
        except Exception:
            continue
        m = re.search(r'\["%s","%s"\],"[^"]*",\d+,"[A-Z]+",\[([\d.]+),(-?[\d.]+),(-?[\d.]+)'
                      % (re.escape(ticker), ex), html)
        if m:
            PRICES[ticker] = float(m.group(1))
            break
    return PRICES[ticker]


def vs_insider(ticker, paid):
    now = price(ticker)
    if not now or not paid:
        return ""
    ratio = now / paid
    if ratio > 3 or ratio < 1 / 3:  # a reverse split (LAB 1:35) or ADS-vs-ordinary share class (WRD), not a real move
        return f" — now ${now:,.2f} (⚠ not comparable to insider ${paid:,.2f}: likely split or share-class difference)"
    return f" — now ${now:,.2f} ({(ratio - 1) * 100:+.1f}% vs insider)"


def tech(ticker):
    tag = indicators.short_tag(indicators.indicators_for(ticker))
    return f" — {tag}" if tag else ""


# ---------------- SEC Form 4 ----------------
def ticker_map():
    data = get("https://www.sec.gov/files/company_tickers.json") or {}
    return {v["ticker"].upper(): (v["cik_str"], v["title"]) for v in data.values()}


def text(node, path):
    el = node.find(path)
    return (el.text or "").strip() if el is not None and el.text else ""


def parse_form4(xml_bytes):
    root = ET.fromstring(xml_bytes)
    owners = []
    for ro in root.findall("reportingOwner"):
        rel = ro.find("reportingOwnerRelationship")
        roles = []
        if rel is not None:
            if text(rel, "isDirector") in ("1", "true"): roles.append("Director")
            if text(rel, "isOfficer") in ("1", "true"): roles.append(text(rel, "officerTitle") or "Officer")
            if text(rel, "isTenPercentOwner") in ("1", "true"): roles.append("10% owner")
        owners.append((text(ro, "reportingOwnerId/rptOwnerName"), ", ".join(roles)))
    txs = []
    for t in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        try:
            shares = float(text(t, "transactionAmounts/transactionShares/value") or 0)
            price = float(text(t, "transactionAmounts/transactionPricePerShare/value") or 0)
        except ValueError:
            shares, price = 0.0, 0.0
        txs.append({
            "date": text(t, "transactionDate/value"),
            "code": text(t, "transactionCoding/transactionCode"),
            "ad": text(t, "transactionAmounts/transactionAcquiredDisposedCode/value"),
            "shares": shares, "price": price, "value": shares * price,
            "after": text(t, "postTransactionAmounts/sharesOwnedFollowingTransaction/value"),
            "planned": text(t, "aff10b5One") in ("1", "true"),
        })
    return owners, txs


def insider_activity(ticker, cik, since):
    subs = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    if not subs:
        return []
    SIC[ticker] = subs.get("sic", "")
    r = subs["filings"]["recent"]
    out = []
    for form, acc, fdate, doc in zip(r["form"], r["accessionNumber"], r["filingDate"], r["primaryDocument"]):
        if form not in ("4", "4/A") or fdate < since:
            continue
        raw_doc = doc.split("/")[-1]  # strip xsl rendering prefix to get raw XML
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{raw_doc}"
        xml = get(url, as_json=False)
        if not xml:
            continue
        try:
            owners, txs = parse_form4(xml)
        except ET.ParseError:
            continue
        o_name, o_role = (owners or [("?", "")])[0]
        if len(owners) > 1:
            o_name += f" (+{len(owners) - 1} related joint filers)"
        for t in txs:
            out.append({"ticker": ticker, "filed": fdate, "accession": acc, "owner": o_name,
                        "role": o_role, "link": url.rsplit("/", 1)[0] + "/", **t})
    return out


def score_insiders(rows, cfg):
    """Flag the things that historically matter: open-market buys, clusters, size."""
    alerts = []
    buys = [r for r in rows if r["code"] == "P"]
    by_ticker = {}
    for b in buys:
        by_ticker.setdefault(b["ticker"], set()).add(b["owner"].split(" (+")[0])
    for b in buys:
        flags = ["open-market BUY"]
        if b["value"] >= cfg.get("big_buy_usd", 100_000): flags.append(f"large (${b['value']:,.0f})")
        if len(by_ticker[b["ticker"]]) >= 2: flags.append(f"CLUSTER: {len(by_ticker[b['ticker']])} insiders buying")
        if any(k in b["role"].upper() for k in ("CEO", "CFO", "CHIEF", "PRESIDENT")): flags.append("C-suite")
        if b["planned"]: flags.append("10b5-1 planned (less signal)")
        alerts.append((b, flags))
    big_sell = cfg.get("big_sell_usd", 1_000_000)
    for s in rows:
        if s["code"] == "S" and s["value"] >= big_sell:
            alerts.append((s, [f"large SELL (${s['value']:,.0f})"] + (["10b5-1 planned"] if s["planned"] else [])))
    return alerts


def market_scan(state, min_usd, max_pages=8):
    """Every new Form 4 across the whole market since the last run; keep big open-market buys."""
    last = state.get("market_last", "")
    newest, accs = last, []
    for page in range(max_pages):
        feed = get("https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=4&owner=include"
                   f"&count=100&start={page * 100}&output=atom", as_json=False)
        if not feed:
            break
        entries = re.findall(rb"<entry>.*?</entry>", feed, re.S)
        stop = False
        for e in entries:
            upd = re.search(rb"<updated>(.*?)</updated>", e).group(1).decode()
            if last and upd <= last:
                stop = True; break
            newest = max(newest, upd)
            if b"(Issuer)" in e:
                href = re.search(rb'href="(.*?)"', e).group(1).decode()
                accs.append(href.rsplit("/", 1)[0])
        if stop or not last or len(entries) < 100:
            break  # first run: just the latest page
    state["market_last"] = newest
    hits = []
    for folder in dict.fromkeys(accs):
        idx = get(folder + "/index.json")
        xml_name = next((f["name"] for f in (idx or {}).get("directory", {}).get("item", [])
                         if f["name"].endswith(".xml")), None)
        if not xml_name:
            continue
        xml = get(f"{folder}/{xml_name}", as_json=False)
        try:
            owners, txs = parse_form4(xml)
            sym = text(ET.fromstring(xml), "issuer/issuerTradingSymbol").upper()
        except Exception:
            continue
        buys = [t for t in txs if t["code"] == "P"]
        total = sum(t["value"] for t in buys)
        if total >= min_usd:
            o_name, o_role = (owners or [("?", "")])[0]
            hits.append({"ticker": sym, "owner": o_name, "role": o_role, "total": total,
                         "shares": sum(t["shares"] for t in buys), "dates": sorted({t["date"] for t in buys}),
                         "planned": any(t["planned"] for t in buys), "link": folder + "/",
                         "acc": folder.rsplit("/", 1)[1]})
    return hits


def activist_scan(state, cik_to_ticker, watched, max_pages=3):
    """New Schedule 13D filings (5%+ owner who intends to influence the company)."""
    last = state.get("13d_last", "")
    newest, filings = last, {}
    for page in range(max_pages):
        feed = get("https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=SCHEDULE+13D"
                   f"&owner=include&count=100&start={page * 100}&output=atom", as_json=False)
        if not feed:
            break
        entries = re.findall(rb"<entry>.*?</entry>", feed, re.S)
        stop = False
        for e in entries:
            upd = re.search(rb"<updated>(.*?)</updated>", e).group(1).decode()
            if last and upd <= last:
                stop = True; break
            newest = max(newest, upd)
            m = re.search(rb"<title>(.*?) - (.*?) \((\d+)\) \((Filed by|Subject)\)</title>", e)
            acc = re.search(rb"accession-number=([\d-]+)", e)
            if not m or not acc:
                continue
            href = re.search(rb'href="(.*?)"', e).group(1).decode()
            f = filings.setdefault(acc.group(1).decode(), {"form": m.group(1).decode(), "link": href,
                                                          "date": upd[:10]})
            name = m.group(2).decode().replace("&amp;", "&")
            if m.group(4) == b"Subject":
                f["subject"] = name
                f["ticker"] = cik_to_ticker.get(int(m.group(3)), "")
            else:
                f.setdefault("filers", []).append(name)
        if stop or not last or len(entries) < 100:
            break
    state["13d_last"] = newest
    out = []
    for acc, f in filings.items():
        amended = f["form"].endswith("/A")
        if amended and f.get("ticker") not in watched:
            continue  # amendments only matter for names we follow
        out.append({**f, "acc": acc, "amended": amended})
    return out


# ---------------- Government watch ----------------
def gov_awards(name, since):
    """Federal contracts and grants (USAspending.gov) to a company, by last-modified date."""
    out = []
    for codes in (["A", "B", "C", "D"], ["02", "03", "04", "05"]):
        body = json.dumps({"filters": {"recipient_search_text": [name], "award_type_codes": codes,
                                       "time_period": [{"start_date": since, "end_date": date.today().isoformat(),
                                                        "date_type": "last_modified_date"}]},
                           "fields": ["Award ID", "Recipient Name", "Award Amount", "Awarding Agency",
                                      "Description", "Last Modified Date", "generated_internal_id"],
                           "sort": "Last Modified Date", "order": "desc", "limit": 25}).encode()
        try:
            req = urllib.request.Request("https://api.usaspending.gov/api/v2/search/spending_by_award/",
                                         data=body, headers={"Content-Type": "application/json", "User-Agent": UA})
            d = json.loads(urllib.request.urlopen(req, timeout=40).read())
        except Exception:
            continue
        out += d.get("results", [])
    return out


def gov_news(query):
    """Google News RSS headlines from the last day for a search query."""
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": query + " when:1d", "hl": "en-US", "gl": "US", "ceid": "US:en"})
    try:
        xml = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}),
                                     timeout=30).read()
        root = ET.fromstring(xml)
    except Exception:
        return []
    return [{"title": text(i, "title"), "link": text(i, "link"), "date": text(i, "pubDate")[:16]}
            for i in root.iter("item")]


# ---------------- FDA 510(k) ----------------
def fda_term(name):
    base = re.sub(SUFFIXES, "", name, flags=re.I)
    base = re.sub(r"[^A-Za-z0-9 &-]", " ", base).split()
    return " ".join(base[:2]) if base else name


def fda_clearances(applicant, since):
    since_s = since.replace("-", "")
    q = f'applicant:"{applicant}" AND decision_date:[{since_s} TO {date.today():%Y%m%d}]'
    url = "https://api.fda.gov/device/510k.json?" + urllib.parse.urlencode(
        {"search": q, "sort": "decision_date:desc", "limit": 100})
    d = get(url)
    return d.get("results", []) if d else []


def drug_approvals(sponsor, since):
    since_s = since.replace("-", "")
    first = re.sub(r"[^A-Z0-9]", "", sponsor.upper().split()[0])
    q = (f'(sponsor_name:"{sponsor.upper()}" OR sponsor_name:{first}*) AND '
         f'submissions.submission_status_date:[{since_s} TO {date.today():%Y%m%d}]')
    d = get("https://api.fda.gov/drug/drugsfda.json?" + urllib.parse.urlencode({"search": q, "limit": 100}))
    out = []
    for app in (d or {}).get("results", []):
        names = ", ".join(sorted({p.get("brand_name", "") for p in app.get("products", [])})) or "?"
        for sub in app.get("submissions", []):
            if sub.get("submission_status") == "AP" and sub.get("submission_status_date", "") >= since_s:
                out.append({"date": sub["submission_status_date"], "app": app["application_number"],
                            "name": names, "sponsor": app.get("sponsor_name", ""),
                            "type": f"{sub.get('submission_type', '')} {sub.get('submission_class_code_description', '')}".strip(),
                            "num": sub.get("submission_number", "")})
    return out


# ---------------- main ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-only", action="store_true")
    args = ap.parse_args()

    cfg = load_json(ROOT / "watchlist.json", {})
    tickers = [t.upper() for t in cfg.get("tickers", [])]
    if not tickers:
        sys.exit("No tickers in watchlist.json — add some under \"tickers\".")
    days = cfg.get("lookback_days", 30)
    since = (date.today() - timedelta(days=days)).isoformat()
    state = load_json(ROOT / "state.json", {"seen": []})
    seen = set(state["seen"])
    tmap = ticker_map()

    lines = [f"# Watchlist monitor — {datetime.now():%Y-%m-%d %H:%M} UTC",
             f"Lookback: {days} days (since {since}). Tickers: {', '.join(tickers)}", ""]
    new_count = 0
    run_keys = set()

    lines.append("## Insider activity (SEC Form 4)")
    for t in tickers:
        if t not in tmap:
            lines.append(f"- **{t}**: not found in SEC ticker list"); continue
        cik, name = tmap[t]
        alerts = score_insiders(insider_activity(t, cik, since), cfg)
        if not alerts:
            lines.append(f"- **{t}** ({name}): no open-market buys or large sells"); continue
        lines.append(f"- **{t}** ({name}):")
        # Compare with the MOST RECENT open-market buy, not the first: a founder still buying at higher prices
        # (BORR: $3.38 then $4.18) means the stock is near his latest conviction price, not "already ran".
        buys = [r for r, _ in alerts if r["code"] == "P" and r["price"] > 0 and r["shares"] > 0]
        day_shares = 0
        if buys:
            latest_day = max(r["date"] for r in buys)
            day = [r for r in buys if r["date"] == latest_day]
            day_shares = sum(r["shares"] for r in day)
        if day_shares > 0:  # filings with zero shares or no price would otherwise divide by zero and stop the run
            avg = sum(r["value"] for r in day) / day_shares
            total = sum(r["value"] for r in buys)
            lines.append(f"  - 📌 Latest insider buy {latest_day} @ ${avg:,.2f}{vs_insider(t, avg)}; "
                         f"{len(buys)} buys totalling ${total:,.0f} in window")
        for r, flags in sorted(alerts, key=lambda a: a[0]["date"], reverse=True):
            key = f"f4:{r['accession']}:{r['owner']}:{r['date']}:{r['shares']}:{r['price']}"
            if key in run_keys: continue
            run_keys.add(key)
            is_new = key not in seen
            seen.add(key)
            if args.new_only and not is_new: continue
            new_count += is_new
            lines.append(f"  - {'🆕 ' if is_new else ''}{r['date']} {r['owner']} ({r['role'] or 'insider'}) "
                         f"{CODES.get(r['code'], r['code'])} {r['shares']:,.0f} sh @ ${r['price']:,.2f} "
                         f"— {'; '.join(flags)}{vs_insider(r['ticker'], r['price']) if r['code'] == 'P' else ''}{tech(r['ticker']) if r['code'] == 'P' else ''} — filed {r['filed']} [filing]({r['link']})")

    min_usd = cfg.get("market_min_buy_usd", 250_000)
    lines += ["", f"## Market-wide insider buys ≥ ${min_usd:,.0f} (all new Form 4s since last run)"]
    mhits = market_scan(state, min_usd)
    for h in sorted(mhits, key=lambda h: h["total"], reverse=True):
        key = f"mkt:{h['acc']}"
        is_new = key not in seen
        seen.add(key)
        if args.new_only and not is_new: continue
        new_count += is_new
        star = "⭐ HELD/WATCHED " if h["ticker"] in tickers else ""
        lines.append(f"- {'🆕 ' if is_new else ''}{star}**{h['ticker']}** {h['owner']} ({h['role'] or 'insider'}) "
                     f"bought {h['shares']:,.0f} sh, ${h['total']:,.0f} on {', '.join(h['dates'])}"
                     f"{' (10b5-1 plan)' if h['planned'] else ''}{vs_insider(h['ticker'], h['total'] / h['shares'] if h['shares'] else 0)}{tech(h['ticker'])} [filing]({h['link']})")
    if not mhits:
        lines.append("- none")

    lines += ["", "## Activist / 5%+ stakes (Schedule 13D: all new originals, amendments for watched names)"]
    cik_to_ticker = {}
    for tk, (ck, _) in tmap.items():
        cik_to_ticker.setdefault(ck, tk)
    acts = activist_scan(state, cik_to_ticker, set(tickers))
    for a in sorted(acts, key=lambda a: (a.get("ticker") not in tickers, a["amended"])):
        key = f"13d:{a['acc']}"
        is_new = key not in seen
        seen.add(key)
        if args.new_only and not is_new: continue
        new_count += is_new
        star = "⭐ HELD/WATCHED " if a.get("ticker") in tickers else ""
        lines.append(f"- {'🆕 ' if is_new else ''}{star}**{a.get('ticker') or '(no ticker)'}** {a.get('subject', '?')} — "
                     f"{a['form']} by {', '.join(a.get('filers', ['?']))} ({a['date']}) [filing]({a['link']})")
    if not acts:
        lines.append("- none")

    gw = cfg.get("gov_watch", {})
    if gw:
        lines += ["", "## Government watch: federal awards (USAspending.gov) + gov news"]
        gsince = (date.today() - timedelta(days=cfg.get("gov_lookback_days", 30))).isoformat()
        for t, names in gw.items():
            names = [names] if isinstance(names, str) else names
            for a in [a for n in names for a in gov_awards(n, gsince)]:
                key = f"award:{a.get('generated_internal_id')}:{a.get('Award Amount')}"
                if key in run_keys: continue
                run_keys.add(key)
                is_new = key not in seen
                seen.add(key)
                if args.new_only and not is_new: continue
                new_count += is_new
                lines.append(f"- {'🆕 ' if is_new else ''}⭐ **{t}** {a.get('Awarding Agency')} → {a.get('Recipient Name')}: "
                             f"${(a.get('Award Amount') or 0):,.0f} — {(a.get('Description') or '')[:120]} "
                             f"(updated {str(a.get('Last Modified Date'))[:10]}) "
                             f"[award](https://www.usaspending.gov/award/{a.get('generated_internal_id')})")
        for q in cfg.get("gov_news_queries", []):
            for n in gov_news(q)[:10]:
                key = "news:" + n["title"][:120]
                if key in run_keys: continue
                run_keys.add(key)
                is_new = key not in seen
                seen.add(key)
                if args.new_only and not is_new: continue
                new_count += is_new
                lines.append(f"- {'🆕 ' if is_new else ''}📰 {n['title']} ({n['date']}) [link]({n['link']})")

    lines += ["", "## FDA 510(k) clearances"]
    overrides = cfg.get("fda_applicants", {})
    fda_tickers = [t for t in tickers if t in overrides or SIC.get(t) in HEALTH_SIC]
    for t in fda_tickers:
        names = overrides.get(t) or ([fda_term(tmap[t][1])] if t in tmap else [])
        names = [names] if isinstance(names, str) else names
        hits = [r for n in names for r in fda_clearances(n, since)]
        if not hits:
            lines.append(f"- **{t}** (searched: {', '.join(names) or '-'}): none"); continue
        lines.append(f"- **{t}**:")
        for r in hits:
            key = f"510k:{r['k_number']}"
            is_new = key not in seen
            seen.add(key)
            if args.new_only and not is_new: continue
            new_count += is_new
            lines.append(f"  - {'🆕 ' if is_new else ''}{r['decision_date']} **{r['device_name']}** "
                         f"({r['applicant']}) {r['k_number']} — {r.get('decision_description', '')} "
                         f"[FDA](https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpmn/pmn.cfm?ID={r['k_number']})")

    lines += ["", "## FDA drug approvals (Drugs@FDA)"]
    for t in fda_tickers:
        names = overrides.get(t) or ([fda_term(tmap[t][1])] if t in tmap else [])
        names = [names] if isinstance(names, str) else names
        hits = [r for n in names for r in drug_approvals(n, since)]
        if not hits:
            continue
        lines.append(f"- **{t}**:")
        for r in sorted(hits, key=lambda r: r["date"], reverse=True):
            key = f"drug:{r['app']}:{r['num']}:{r['date']}"
            is_new = key not in seen
            seen.add(key)
            if args.new_only and not is_new: continue
            new_count += is_new
            lines.append(f"  - {'🆕 ' if is_new else ''}{r['date']} **{r['name']}** ({r['sponsor']}) "
                         f"{r['app']} — approved {r['type']}")
    lines.append("- (only tickers with approvals are listed)")

    lines += ["", "## RSI(14) / MACD(12,26,9) — daily closes"]
    rows, missing = indicators.table(tickers)
    lines += rows
    if missing:
        lines.append(f"\nNo price history for: {', '.join(missing)}")

    lines += ["", "## Jonathan's MarketPilot indicators — daily bars (bot number in brackets)"]
    rows, _ = indicators.marketpilot_table(tickers)
    lines += rows

    lines += ["", f"**New since last run: {new_count}**"]
    report = "\n".join(lines)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "latest.md").write_text(report + "\n", encoding="utf-8")
    state["seen"] = sorted(seen)
    (ROOT / "state.json").write_text(json.dumps(state, indent=1), encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
