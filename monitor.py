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
import catalysts
import policy_radar
import indicators
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
UA = "ZeksCasino-watchlist-monitor admin@example.com"  # SEC requires a UA with contact info
CODES = {"P": "BUY (open market)", "S": "SELL (open market)", "A": "grant/award",
         "M": "option exercise", "F": "tax withholding", "G": "gift"}
SIC = {}
HEALTH_SIC = {"2833", "2834", "2835", "2836", "3826", "3841", "3842", "3843", "3844", "3845",
              "3851", "5047", "5122", "8071", "8731"}
SUFFIXES = r"\b(inc|corp|corporation|co|company|ltd|plc|holdings|group|n\.?v|s\.?a|lp|llc)\b\.?"



def session_day():
    """NY date of the latest regular session whose prices quotes show (before 9:30 ET or on weekends, the prior weekday)."""
    from datetime import timedelta
    now = datetime.now(ZoneInfo("America/New_York"))
    d = now.date()
    if now.weekday() >= 5 or (now.hour, now.minute) < (9, 30):
        d -= timedelta(days=1)
        while d.weekday() >= 5:
            d -= timedelta(days=1)
    return d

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


CHANGES = {}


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
            CHANGES[ticker] = float(m.group(3))  # today's % change vs previous close (Google's own figure)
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


MOVE_STEPS = (8, 15, 25, 40)  # % thresholds; a bigger step re-alerts the same day


def live_move(ticker):
    """Latest trade incl. pre-market / after-hours vs the right reference close (Yahoo chart, 5-min bars).

    Regular hours: vs previous close.  After hours: vs today's close.  Pre-market: vs the last close.
    Returns dict(session, last, ref, pct, hi, lo, ts) or None.
    """
    q = urllib.parse.quote(ticker)
    d = None
    for attempt in range(3):  # Yahoo rate-limits bursts; back off and retry
        d = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{q}?range=1d&interval=5m&includePrePost=true")
        if d and d.get("chart", {}).get("result"):
            break
        time.sleep(1.5 * (attempt + 1))
    try:
        r = d["chart"]["result"][0]
        m = r["meta"]
        bars = [(t, c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c]
    except Exception:
        return None
    if not bars:
        return None
    ts, last = bars[-1]
    reg = (m.get("currentTradingPeriod") or {}).get("regular") or {}
    start, end = reg.get("start", 0), reg.get("end", 0)
    close_today = m.get("regularMarketPrice")
    prev = m.get("chartPreviousClose") or m.get("previousClose")
    if m.get("instrumentType") == "CRYPTOCURRENCY":
        session, ref = "24h", prev
    elif ts >= end and end:
        session, ref = "after-hours", close_today
    elif ts < start:
        session, ref = "pre-market", close_today
    else:
        session, ref = "regular", prev
    if not ref:
        return None
    sess = [c for t, c in bars if (t >= end if session == "after-hours" else t < start if session == "pre-market" else True)]
    return {"session": session, "last": last, "ref": ref, "pct": (last / ref - 1) * 100,
            "hi": max(sess or [last]), "lo": min(sess or [last]), "ts": ts}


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
    # aff10b5One sits at the document root in current Form 4 XML; footnotes also name plans
    doc_planned = text(root, "aff10b5One") in ("1", "true") or any(
        "10b5-1" in "".join(f.itertext()) for f in root.findall("footnotes/footnote"))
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
            "planned": doc_planned or text(t, "aff10b5One") in ("1", "true"),
        })
    return owners, txs


def parse_form144(xml_bytes):
    """Electronic Form 144 (notice of PROPOSED sale). No trading symbol in the form: issuer CIK only."""
    raw = xml_bytes.decode("utf-8", "replace") if isinstance(xml_bytes, bytes) else xml_bytes
    raw = re.sub(r'\sxmlns="[^"]*"', ' ', raw, count=1)  # drop default ns; prefixed address nodes are unused
    root = ET.fromstring(raw)

    def ft(path):
        el = root.find(path)
        return (el.text or "").strip() if el is not None and el.text else ""

    def fnum(path):
        try:
            return float(ft(path) or 0)
        except ValueError:
            return 0.0

    rels = [(e.text or "").strip() for e in root.findall("formData/issuerInfo/relationshipsToIssuer/relationshipToIssuer")
            if (e.text or "").strip()]
    return {
        "issuer_cik": ft("formData/issuerInfo/issuerCik"),
        "issuer": ft("formData/issuerInfo/issuerName"),
        "seller": ft("formData/issuerInfo/nameOfPersonForWhoseAccountTheSecuritiesAreToBeSold"),
        "relationship": ", ".join(rels),
        "value": fnum("formData/securitiesInformation/aggregateMarketValue"),
        "units": fnum("formData/securitiesInformation/noOfUnitsSold"),
        "approx_date": ft("formData/securitiesInformation/approxSaleDate"),
        "nature": ft("formData/securitiesToBeSold/natureOfAcquisitionTransaction"),
    }


SUBS = {}
RECENT_INSIDER = {}


def submissions(cik):
    if cik not in SUBS:
        SUBS[cik] = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    return SUBS[cik]


def filing_index(cik, limit=40):
    """Recent filings (form, accession, SEC acceptance time, 8-K items, document URL), newest first."""
    subs = submissions(cik)
    if not subs:
        return []
    r = subs["filings"]["recent"]
    out = []
    for i, form in enumerate(r["form"][:limit]):
        acc = r["accessionNumber"][i]
        doc = r["primaryDocument"][i]
        out.append({"form": form, "accession": acc, "filed": r["filingDate"][i],
                    "accepted": (r.get("acceptanceDateTime") or [None] * (i + 1))[i],
                    "items": (r.get("items") or [""] * (i + 1))[i] or "",
                    "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"})
    return out


def insider_activity(ticker, cik, since):
    subs = submissions(cik)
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
        if len(by_ticker[b["ticker"]]) >= 2: flags.append(f"CLUSTER: {len(by_ticker[b['ticker']])} different insiders bought in the lookback window")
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


def form144_scan(state, min_usd, watched, max_pages=6):
    """New Form 144 notices of PROPOSED insider sales — early warning before the Form 4 confirms a sale.
    Keeps market-wide filings >= min_usd and any filing on a watched name."""
    last = state.get("form144_last", "")
    newest, folders = last, []
    for page in range(max_pages):
        feed = get("https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=144&owner=include"
                   f"&count=100&start={page * 100}&output=atom", as_json=False)
        if not feed:
            break
        entries = re.findall(rb"<entry>.*?</entry>", feed, re.S)
        stop = False
        for e in entries:
            m_upd = re.search(rb"<updated>(.*?)</updated>", e)
            m_href = re.search(rb'href="(.*?)"', e)
            if not m_upd or not m_href:
                continue
            upd = m_upd.group(1).decode()
            if last and upd <= last:
                stop = True; break
            newest = max(newest, upd)
            folders.append(m_href.group(1).decode().rsplit("/", 1)[0])
        if stop or not last or len(entries) < 100:
            break  # first run: just the latest page
    state["form144_last"] = newest
    rev = {}
    for tk, (ck, _) in ticker_map().items():
        rev.setdefault(int(ck), tk)
    hits = []
    for folder in dict.fromkeys(folders):
        xml = get(folder + "/primary_doc.xml", as_json=False)
        if not xml:
            continue
        try:
            f = parse_form144(xml)
        except Exception:
            continue
        f["ticker"] = rev.get(int(f["issuer_cik"])) if f["issuer_cik"].isdigit() else None
        if f["value"] >= min_usd or (f["ticker"] and f["ticker"] in watched):
            f["acc"] = folder.rsplit("/", 1)[1]
            f["link"] = folder + "/"
            hits.append(f)
    return hits


def connected_scan(cfg, since):
    """Track named individuals/entities by their SEC reporting-owner CIK (watchlist.json → connected_people):
    their recent Form 4 open-market buys (and large sells) across EVERY issuer, watched or not."""
    people = cfg.get("connected_people", [])
    big_sell = cfg.get("big_sell_usd", 1_000_000)
    out = []
    for p in people:
        cik_raw = str(p.get("cik", "")).lstrip("0")
        if not cik_raw.isdigit():
            continue
        cik = int(cik_raw)
        subs = submissions(cik)
        if not subs:
            continue
        label = p.get("label") or subs.get("name") or str(cik)
        r = subs["filings"]["recent"]
        for form, acc, fdate, doc in zip(r["form"], r["accessionNumber"], r["filingDate"], r["primaryDocument"]):
            if form not in ("4", "4/A"):
                continue
            if fdate < since:
                break  # recent filings are newest-first
            raw_doc = doc.split("/")[-1]  # strip xsl rendering prefix
            url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{raw_doc}"
            xml = get(url, as_json=False)
            if not xml:
                continue
            try:
                _owners, txs = parse_form4(xml)
                sym = text(ET.fromstring(xml), "issuer/issuerTradingSymbol").upper()
            except Exception:
                continue
            picks = [(t, "BUY") for t in txs if t["code"] == "P"]
            picks += [(t, "SELL") for t in txs if t["code"] == "S" and t["value"] >= big_sell]
            for t, kind in picks:
                out.append({"label": label, "cik": cik, "ticker": sym, "kind": kind, "acc": acc,
                            "shares": t["shares"], "price": t["price"], "value": t["value"],
                            "date": t["date"], "planned": t["planned"], "link": url.rsplit("/", 1)[0] + "/"})
    return out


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
        RECENT_INSIDER[t] = alerts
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
        if day_shares > 0 and not args.new_only:  # summary line: full report only, never a "new" alert on its own
            # (zero shares or no price would otherwise divide by zero and stop the run)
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

    f144_min = cfg.get("form144_min_usd", 5_000_000)
    lines += ["", f"## Planned insider sales — Form 144 notices (watched names any size; market-wide ≥ ${f144_min:,.0f})"]
    f144 = form144_scan(state, f144_min, set(tickers))
    for h in sorted(f144, key=lambda h: h["value"], reverse=True):
        key = f"144:{h['acc']}"
        is_new = key not in seen
        seen.add(key)
        if args.new_only and not is_new: continue
        new_count += is_new
        star = "⭐ HELD/WATCHED " if h.get("ticker") in tickers else ""
        name = f"**{h['ticker']}**" if h.get("ticker") else f"{h['issuer']}"
        lines.append(f"- {'🆕 ' if is_new else ''}{star}{name} {h['seller']} ({h['relationship'] or 'insider'}) "
                     f"plans to sell {h['units']:,.0f} sh, ${h['value']:,.0f}"
                     f"{' — acquired via ' + h['nature'] if h['nature'] else ''}"
                     f"{' (approx sale ' + h['approx_date'] + ')' if h['approx_date'] else ''} [filing]({h['link']})")
    if not f144 and not args.new_only:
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

    if cfg.get("connected_people"):
        lines += ["", "## Connected people — tracked insiders' Form 4 trades (billionaires / activists / entities, by reporting-owner CIK)"]
        conn = connected_scan(cfg, since)
        for c in sorted(conn, key=lambda c: c["value"], reverse=True):
            key = f"conn:{c['cik']}:{c['acc']}:{c['date']}:{c['shares']}:{c['price']}:{c['kind']}"
            is_new = key not in seen
            seen.add(key)
            if args.new_only and not is_new: continue
            new_count += is_new
            star = "⭐ " if c["ticker"] in tickers else ""
            vs = vs_insider(c["ticker"], c["price"]) if c["kind"] == "BUY" and c["price"] > 0 else ""
            lines.append(f"- {'🆕 ' if is_new else ''}**{c['label']}** {c['kind']} {star}{c['ticker'] or '?'}: "
                         f"{c['shares']:,.0f} sh @ ${c['price']:,.2f} (${c['value']:,.0f}) on {c['date']}"
                         f"{' (10b5-1)' if c['planned'] else ''}{vs} [filing]({c['link']})")
        if not conn and not args.new_only:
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

    # ---- Policy radar: government actions and Congress trades mapped to exposed stocks (policy_radar.py) ----
    lines += ["", "## Policy radar (Federal Register, White House, Congress trades, contract size vs market value)"]
    held = set(tickers)

    def theme_txt(themes):
        if not themes:
            return ""
        parts = []
        for name, tks in themes[:3]:
            parts.append(f"{name}: " + ", ".join(f"**{x}**" if x in held else x for x in tks[:8]))
        return " — exposed: " + "; ".join(parts)

    pol_items = []
    try:
        for d in policy_radar.white_house(days=cfg.get("policy_days", 4)):
            pol_items.append((d["key"], f"🏛️ White House ({d['date']}): {d['title']}{theme_txt(d['themes'])} [link]({d['link']})"))
        for d in policy_radar.federal_register(days=cfg.get("policy_days", 4)):
            pol_items.append((d["key"], f"📜 Federal Register {d['kind']} ({d['date']}, {d['agency']}): {d['title']}"
                                         f"{theme_txt(d['themes'])} [link]({d['link']})"))
        trades = policy_radar.house_trades(ROOT / "policy_cache.json", days=cfg.get("congress_days", 21))
        for t in policy_radar.congress_signals(trades, held):
            star = "⭐ " if t["ticker"] in held else ""
            pol_items.append((f"pol:ptr:{t['doc']}:{t['ticker']}:{t['asset']}:{t['date']}",
                              f"🗳️ {star}{t['member']} ({t['district']}) BOUGHT **{t['ticker']}** "
                              f"{'options' if t['asset'] == 'OP' else 'stock'} {t['amount']} on {t['date']} "
                              f"(filed {t['filed']}; {', '.join(t['why'])}) [report]({t['link']})"))
        for a in policy_radar.big_awards(tmap, price, days=cfg.get("award_days", 7),
                                         min_ratio=cfg.get("award_min_ratio", 0.03)):
            star = "⭐ " if a["ticker"] in held else ""
            pol_items.append((a["key"], f"💵 {star}**{a['ticker']}** won ${a['amount'] / 1e6:,.1f}M in federal obligations "
                                        f"({a['n']} actions, top: {a['agency']}, {a['date']}) = **{a['ratio']:.1%} of its "
                                        f"${a['mcap'] / 1e6:,.0f}M market value** — {a['desc']} [award]({a['link']})"))
    except Exception as e:
        lines.append(f"- policy radar error: {e}")
    shown = 0
    for key, line in pol_items:
        if key in run_keys:
            continue
        run_keys.add(key)
        is_new = key not in seen
        seen.add(key)
        if args.new_only and not is_new:
            continue
        new_count += is_new
        shown += 1
        lines.append(f"- {'🆕 ' if is_new else ''}{line}")
    if not shown:
        lines.append("- nothing new")

    # ---- Catalyst calendar: future dates read from SEC filing text (catalysts.py; handoff sections 4-5) ----
    now_utc = datetime.now(timezone.utc)
    cat_path = ROOT / "catalysts.json"
    cdb = catalysts.load(cat_path)
    recent_cut = (date.today() - timedelta(days=cfg.get("catalyst_filing_days", 200))).isoformat()
    findex = {t: [f for f in filing_index(tmap[t][0]) if f["filed"] >= recent_cut] for t in tickers if t in tmap}
    res = catalysts.refresh(cdb, lambda u: get(u, as_json=False), findex, {t: tmap[t][0] for t in findex},
                            max_docs=cfg.get("catalyst_docs_per_run", 40))
    # Hand-entered catalysts that filings state only relatively (IPO lock-up "180 days after the prospectus"):
    # watchlist.json "manual_catalysts", each with its source filing. Saved like any other event (alerts once).
    for m in cfg.get("manual_catalysts", []):
        mid = "manual-" + catalysts.hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()[:16]
        new_m = catalysts.save(cdb, [{"id": mid, "cik": None, "company": None, "accession": None, "section": None,
                                      "context": "", "precision": "day" if m["window_start"] == m["window_end"] else "range",
                                      "date_text": m["window_start"], "evidence_class": "MANUAL_FROM_PRIMARY_SOURCE",
                                      **m}])
        res["new"] += new_m
    catalysts.store(cat_path, cdb)
    lines += ["", "## Catalyst calendar (future dates found in SEC filing text; a date is not proof of a move)"]
    cal = catalysts.calendar(cdb, now_utc, horizon_days=30, symbols=set(tickers))
    new_ids = {e["id"] for e in res["new"]}
    shown, shown_quotes = 0, set()
    for e in cal:
        # S-1, S-1/A, FWP and 424B repeat the same sentence: show it once (the stored events keep every filing)
        qkey = (e["symbol"], re.sub(r"[\W\d]+", "", e["quote"].lower())[:160], e["window_start"])
        if qkey in shown_quotes:
            seen.add(f"cat:{e['id']}")
            continue
        shown_quotes.add(qkey)
        w = e["watch"]
        if w["bucket"] == "passed":
            continue
        # "inferred" = a future date next to an event word with no commitment in the wording (e.g. a currency hedge
        # "with maturity in November"): kept in catalysts.json, shown only for listing / split / FDA events
        if e["certainty"] == "inferred" and e["category"] not in ("listing_compliance", "reverse_split", "regulatory_fda"):
            continue
        soon = w["bucket"] in ("event window open", "1 day", "3 days", "7 days", "14 days")
        key = f"cat:{e['id']}"
        is_new = key not in seen and e["id"] in new_ids
        seen.add(key)
        if args.new_only and not is_new:
            continue
        if not (soon or is_new) or shown >= 40:
            continue
        shown += 1
        new_count += is_new
        when = e["window_start"] if e["window_start"] == e["window_end"] else f"{e['window_start']}..{e['window_end']}"
        lines.append(f"- {'🆕 ' if is_new else ''}⭐ **{e['symbol']}** [{w['bucket']}] {when} "
                     f"{e['category']} ({e['certainty']}, {e['precision']}) — \"{e['quote'][:220]}\" "
                     f"— {e['form']} accepted {str(e.get('accepted_at'))[:16]} [filing]({e['url']})")
    if not shown and not args.new_only:
        lines.append("- none in the next 14 days")
    lines.append(f"- (read {res['parsed']} filings this run, {res['pending']} waiting; "
                 f"{len(cdb['events'])} dated events stored)")

    # ---- Sudden-move investigation (handoff section 16): checks, not conclusions; unknown is a valid answer ----
    thr = cfg.get("move_alert_pct", 15)
    for t in tickers:
        price(t)
    movers = [t for t in tickers if abs(CHANGES.get(t, 0)) >= thr]
    lines += ["", f"## Sudden moves ≥ {thr}% today (automatic investigation)"]
    for t in sorted(movers, key=lambda x: -abs(CHANGES[x])):
        chg = CHANGES[t]
        # key by the New York trading day: after 7 PM ET the UTC date rolls over and the same session's move re-alerted
        ny_day = session_day()
        key = f"move:{t}:{ny_day}:{'up' if chg > 0 else 'down'}"
        is_new = key not in seen
        seen.add(key)
        if args.new_only and not is_new:
            continue
        new_count += is_new
        lines.append(f"- {'🆕 ' if is_new else ''}⭐ **{t}** {chg:+.1f}% today, now ${price(t):,.4g}")
        fl = filing_index(tmap[t][0]) if t in tmap else []
        explanations = []
        fresh = [f for f in fl if (f["filed"] or "") >= (date.today() - timedelta(days=3)).isoformat()]
        for f in fresh[:5]:
            lines.append(f"  - filing {f['form']} {('items ' + f['items']) if f['items'] else ''} accepted "
                         f"{str(f['accepted'])[:16]} [link]({f['url']})")
        if fresh:
            explanations.append("new SEC filing in the last 3 days (read it: it may be the cause)")
        near = [e for e in catalysts.calendar(cdb, now_utc, horizon_days=3, symbols={t}, include_passed_days=3)]
        for e in near[:3]:
            lines.append(f"  - catalyst window {e['window_start']}..{e['window_end']} ({e['certainty']}): "
                         f"\"{e['quote'][:160]}\" [filing]({e['url']})")
        if near:
            explanations.append("a filing-stated milestone falls within 3 days (timing match only, causation unproven)")
        buys = [r for r, _ in RECENT_INSIDER.get(t, []) if r["code"] == "P"]
        if buys:
            lines.append(f"  - insider open-market buys in lookback: {len(buys)}, ${sum(r['value'] for r in buys):,.0f}, "
                         f"latest {max(r['date'] for r in buys)}")
            explanations.append("recent insider buying (public; does not prove advance knowledge)")
        # search by company name + ticker: a bare ticker matches unrelated outlets (SANA = Syrian news agency)
        cname = " ".join(re.sub(SUFFIXES, "", tmap[t][1], flags=re.I).strip(" ,.").split()[:2]) if t in tmap else t
        heads = [n for n in gov_news(f'"{cname}" {t}')
                 if not re.search(r"interactive stock chart|\b(call|put) stock\b|\d{6}[CP]\d{8}", n["title"], re.I)][:3]  # Google News RSS, last day (headline only: a lead, not a verified cause)
        for n in heads:
            lines.append(f"  - news: {n['title'][:150]} ({n['date']}) [link]({n['link']})")
        if heads:
            explanations.append("news headlines in the last day (unverified; read before trusting)")
        risk = []
        for f in fl:
            if (f["filed"] or "") < (date.today() - timedelta(days=90)).isoformat():
                continue
            items = set(x.strip() for x in f["items"].split(","))
            if f["form"].startswith("8-K") and "3.01" in items: risk.append("delisting notice (8-K 3.01)")
            if f["form"].startswith("8-K") and {"5.03", "3.03"} <= items: risk.append("reverse-split charter change")
            if f["form"] in ("S-1", "S-3", "S-1/A", "S-3/A") or f["form"].startswith("424B"): risk.append("share offering / dilution")
            if f["form"] in ("NT 10-K", "NT 10-Q"): risk.append("late filing")
            if f["form"].startswith("8-K") and "1.03" in items: risk.append("bankruptcy")
        if risk:
            lines.append(f"  - risk flags (90 days): {', '.join(sorted(set(risk)))}")
        lines.append("  - likely explanations, ranked: " + ("; ".join(explanations) if explanations else
                     "**cause unknown** from filings, catalysts and insider data") +
                     ". Not checked automatically: volume vs baseline (no volume feed), short interest, sector/BTC move.")
    if not movers and not args.new_only:
        lines.append("- none")

    # ---- Company press releases (wire services post before the SEC filing; Capricor's Dec 1 call was a press
    # release only). Google News restricted to the three main wires, last day, company names of watched names. ----
    lines += ["", "## Company press releases (GlobeNewswire / Business Wire / PR Newswire, last day)"]
    shown_pr = 0
    for t in cfg.get("chart_watch", []):
        if t not in tmap:
            continue
        pn = cfg.get("pr_names", {})
        nm = pn[t] if t in pn else " ".join(re.sub(SUFFIXES, "", tmap[t][1], flags=re.I).strip(" ,.").split()[:3])
        if not nm:
            continue  # pr_names "" = skip (generic names such as Strategy/MSTR match unrelated headlines)
        q = f'"{nm}" (site:globenewswire.com OR site:businesswire.com OR site:prnewswire.com)'
        first = nm.split()[0].lower()
        for n in [n for n in gov_news(q) if first in n["title"].lower()
                  and not re.search(r"shareholder (investigation|alert)|class action|investors who (lost|suffered)|"
                                    r"securities fraud|securities law|law firm|law group|lawsuit|\bsued\b|class action|your rights|deadline alert|reminds investors|investor counsel|encourages|\burges\b|investigation", n["title"], re.I)][:3]:
            key = "pr:" + n["title"][:120]
            if key in run_keys:
                continue
            run_keys.add(key)
            is_new = key not in seen
            seen.add(key)
            if args.new_only and not is_new:
                continue
            new_count += is_new
            shown_pr += 1
            lines.append(f"- {'🆕 ' if is_new else ''}⭐ **{t}** {n['title'][:170]} ({n['date']}) [link]({n['link']})")
    if not shown_pr and not args.new_only:
        lines.append("- none")

    # ---- Big moves incl. pre-market / after-hours on every watched name (news often lands after the 4 PM close) ----
    lines += ["", f"## Big moves on watched names incl. pre-market / after-hours (≥{MOVE_STEPS[0]}%)"]
    from concurrent.futures import ThreadPoolExecutor
    watched_all = sorted(set(tickers) | set(cfg.get("chart_watch", [])) | set(cfg.get("price_alerts", {}))
                         | set(cfg.get("move_watch_extra", [])))
    with ThreadPoolExecutor(3) as ex:
        moves = dict(zip(watched_all, ex.map(live_move, watched_all)))
    shown_mv = 0
    for t, mv in sorted(moves.items(), key=lambda kv: -abs(kv[1]["pct"]) if kv[1] else 0):
        if not mv or abs(mv["pct"]) < MOVE_STEPS[0]:
            continue
        step = max(s for s in MOVE_STEPS if abs(mv["pct"]) >= s)
        day = datetime.fromtimestamp(mv["ts"], ZoneInfo("America/New_York")).date()
        base = f"move:{t}:{day}:{mv['session']}:{'up' if mv['pct'] > 0 else 'down'}"
        key = f"{base}:{step}"
        # new only if this step is higher than any step already alerted (a fade from 25% to 24% is not news)
        is_new = not any(f"{base}:{s}" in seen for s in MOVE_STEPS if s >= step)
        seen.add(key)
        if args.new_only and not is_new:
            continue
        new_count += is_new
        shown_mv += 1
        lv = cfg.get("price_alerts", {}).get(t, {})
        hits = [f"{k} your ${lv[k]:,} level" for k in ("above", "below")
                if lv.get(k) is not None and ((k == "above" and mv["last"] >= lv[k]) or (k == "below" and mv["last"] <= lv[k]))]
        ref_name = {"after-hours": "today's close", "pre-market": "last close", "regular": "previous close",
                    "24h": "UTC-day open"}[mv["session"]]
        lines.append(f"- {'🆕 ' if is_new else ''}⭐ **{t}** {mv['session']} ${mv['last']:,.4g} "
                     f"({mv['pct']:+.1f}% vs {ref_name} ${mv['ref']:,.4g}; session range ${mv['lo']:,.4g}-${mv['hi']:,.4g})"
                     + (f" — {', '.join(hits)}" if hits else "")
                     + (" — thin extended-hours trading, can reverse at the open" if mv["session"] in ("after-hours", "pre-market") else ""))
    if not shown_mv and not args.new_only:
        lines.append("- none")

    # ---- Chart watch: live price levels (watchlist.json "price_alerts") + daily chart signals on chart_watch names ----
    lines += ["", "## Chart watch (live Google Finance price; daily RSI / MACD / 20-day range)"]
    ny_day = session_day()
    shown_cw = 0
    for t, lv in cfg.get("price_alerts", {}).items():
        p = price(t)
        if p is None:
            continue
        for kind, level in (("below", lv.get("below")), ("above", lv.get("above"))):
            if level is None or not ((kind == "below" and p <= level) or (kind == "above" and p >= level)):
                continue
            key = f"level:{t}:{kind}:{level}:{ny_day}"
            is_new = key not in seen
            seen.add(key)
            if args.new_only and not is_new:
                continue
            new_count += is_new
            shown_cw += 1
            lines.append(f"- {'🆕 ' if is_new else ''}⭐ **{t}** ${p:,.4g} is {kind} your ${level:,} level "
                         f"({CHANGES.get(t, 0):+.1f}% today) — {lv.get('note', '')}")
    for t in cfg.get("chart_watch", []):
        tch = indicators.indicators_for(t)
        mp = indicators.marketpilot_for(t)
        p = price(t)
        if not tch or not mp or p is None:
            continue
        sig = []
        if tch.get("cross") and tch.get("cross_days_ago") == 0:
            sig.append(f"MACD {tch['cross'].replace(' cross', '')} cross today")
        r = tch.get("rsi")
        if r is not None and r < 30:
            sig.append(f"RSI {r:.0f} oversold")
        elif r is not None and r > 70:
            sig.append(f"RSI {r:.0f} overbought")
        if mp.get("donchian_hi") and p > mp["donchian_hi"]:
            sig.append(f"breaking above its 20-day high ${mp['donchian_hi']:,.4g}")
        if mp.get("donchian_lo") and p < mp["donchian_lo"]:
            sig.append(f"breaking below its 20-day low ${mp['donchian_lo']:,.4g}")
        for s_ in sig:
            key = f"chart:{t}:{s_.split(' ')[0]}:{s_.split(' ')[1]}:{ny_day}"
            is_new = key not in seen
            seen.add(key)
            if args.new_only and not is_new:
                continue
            new_count += is_new
            shown_cw += 1
            lines.append(f"- {'🆕 ' if is_new else ''}⭐ **{t}** ${p:,.4g} ({CHANGES.get(t, 0):+.1f}% today): {s_}")
    if not shown_cw and not args.new_only:
        lines.append("- nothing crossed")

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
