"""Policy radar: early signs that a government action could move a stock.

Public sources only, no keys:
- Federal Register API: presidential documents (executive orders, memoranda, proclamations) and
  final/proposed rules whose text hits a policy theme.
- whitehouse.gov/presidential-actions: actions often appear here a few days before the Federal Register.
- House Clerk periodic transaction reports (STOCK Act): stock and option trades by members of Congress.
- USAspending.gov: new federal awards to listed companies, sized against the company's market value.

Each item is tagged with the policy themes it touches and the listed companies most exposed to them.
Theme -> ticker lists are a starting map of the obvious public names, not research: verify before acting.
"""
import io
import json
import re
import subprocess
import tempfile
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

UA_SEC = "ZeksCasino-watchlist-monitor admin@example.com"
UA_WEB = "Mozilla/5.0 (research monitor)"

# theme: (regex over title/abstract text, exposed tickers)
THEMES = {
    "quantum": (r"quantum|post-quantum|cryptograph", ["IONQ", "RGTI", "QBTS", "QUBT", "INFQ", "XNDU", "QNT", "ARQQ", "LAES"]),
    "nuclear": (r"nuclear|uranium|reactor|enrichment", ["SMR", "OKLO", "NNE", "LEU", "CCJ", "UUUU", "URG", "BWXT"]),
    "critical minerals": (r"critical mineral|rare earth|lithium|cobalt|graphite|antimony|gallium|germanium|tungsten",
                          ["MP", "USAR", "UAMY", "CRML", "TMC", "NB", "LAC"]),
    "drones / defense tech": (r"\bdrone|unmanned|counter-UAS|\bUAS\b|hypersonic", ["KTOS", "AVAV", "UMAC", "RCAT", "ONDS", "PDYN"]),
    "shipbuilding": (r"shipbuild|maritime|naval vessel|shipyard", ["HII", "GD"]),
    "space": (r"\bspace\b|satellite|launch vehicle|lunar", ["SPCX", "RKLB", "ASTS", "LUNR"]),
    "crypto": (r"bitcoin|digital asset|crypto|stablecoin|blockchain", ["MSTR", "GLXY", "COIN"]),
    "semiconductors": (r"semiconductor|\bchips?\b|CHIPS Act|advanced computing|integrated circuit", ["NVDA", "INTC", "MU", "AMD", "TSEM", "SNDK"]),
    "AI / data centers / grid": (r"artificial intelligence|data center|\bgrid\b|transmission|power plant",
                                 ["NVDA", "BE", "VST", "CEG", "SMR", "OKLO"]),
    "drug pricing / FDA": (r"drug pric|most favored nation|pharmaceutical|prescription drug|biosimilar",
                           ["LLY", "PFE", "NVO", "MRK"]),
    "tariffs / steel / trade": (r"tariff|section 232|section 301|steel|aluminum|import", ["NUE", "CLF", "STLD", "AA"]),
    "oil / LNG / refining": (r"\boil\b|petroleum|refin|natural gas|\bLNG\b|offshore", ["DINO", "MPC", "PSX", "PBF", "LNG", "BORR"]),
    "cannabis": (r"cannabis|marijuana|schedule III", ["GTBIF", "TLRY", "CGC"]),
    "housing finance": (r"fannie mae|freddie mac|mortgage|housing finance", ["FNMA", "FMCC"]),
    "shipping": (r"shipping|tanker|vessel", ["DHT", "INSW", "NAT", "TEN", "ASC", "LPG", "SB", "EDRY"]),
}

CEREMONIAL = re.compile(r"nominations?|withdrawals?|\bday, 20\d\d|\bweek, 20\d\d|\bmonth, 20\d\d|anniversary|"
                        r"in honor|death of|flags? .*half-staff|thanksgiving|veterans day", re.I)


def _fetch(url, ua=UA_WEB, data=None, headers=None, timeout=40):
    h = {"User-Agent": ua}
    h.update(headers or {})
    try:
        return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout).read()
    except Exception:
        return None


def themes_for(text):
    """[(theme, tickers)] whose pattern appears in text."""
    return [(name, tickers) for name, (pat, tickers) in THEMES.items() if re.search(pat, text or "", re.I)]


# ---------------- Federal Register ----------------
def federal_register(days=3):
    """Presidential documents (all) and rules / proposed rules that hit a theme, published in the last `days`."""
    since = (date.today() - timedelta(days=days)).isoformat()
    fields = ["title", "abstract", "document_number", "html_url", "publication_date", "type", "agencies", "subtype"]
    out = []

    def query(params):
        q = [("per_page", "100"), ("order", "newest"), ("conditions[publication_date][gte]", since)]
        q += [("fields[]", f) for f in fields] + params
        raw = _fetch("https://www.federalregister.gov/api/v1/documents.json?" + urllib.parse.urlencode(q))
        try:
            return json.loads(raw).get("results", []) if raw else []
        except Exception:
            return []

    for d in query([("conditions[type][]", "PRESDOCU")]):
        out.append(d)
    pattern = "|".join(f"({p})" for p, _ in THEMES.values())
    for d in query([("conditions[type][]", "RULE"), ("conditions[type][]", "PRORULE"),
                    ("conditions[significant]", "1")]):
        if re.search(pattern, f"{d.get('title')} {d.get('abstract')}", re.I):
            out.append(d)
    items = []
    for d in out:
        text = f"{d.get('title')} {d.get('abstract') or ''}"
        if CEREMONIAL.search(d.get("title") or ""):
            continue
        items.append({"key": f"pol:fr:{d.get('document_number')}", "date": d.get("publication_date"),
                      "kind": (d.get("subtype") or d.get("type") or "").strip(),
                      "agency": ", ".join(a.get("name", "") for a in (d.get("agencies") or [])[:2]),
                      "title": d.get("title"), "link": d.get("html_url"), "themes": themes_for(text)})
    return items


# ---------------- White House ----------------
def white_house(days=4):
    raw = _fetch("https://www.whitehouse.gov/presidential-actions/")
    if not raw:
        return []
    html = raw.decode("utf-8", "ignore")
    cut = date.today() - timedelta(days=days)
    links = re.findall(r'<h2[^>]*wp-block-post-title[^>]*>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', html, re.S)
    times = re.findall(r'<time datetime="([^"]+)"', html)
    items = []
    for i, (url, title) in enumerate(links):
        title = re.sub(r"<[^>]+>", "", title)
        title = (title.replace("&#8217;", "'").replace("&#8216;", "'").replace("&#8220;", '"')
                 .replace("&#8221;", '"').replace("&amp;", "&").replace("&#8211;", "-").strip())
        when = times[i][:10] if i < len(times) else ""
        if when and date.fromisoformat(when) < cut:
            continue
        if CEREMONIAL.search(title):
            continue
        items.append({"key": f"pol:wh:{url.rstrip('/').rsplit('/', 1)[-1]}", "date": when, "title": title.title()
                      if title.isupper() else title, "link": url, "themes": themes_for(title)})
    return items


# ---------------- Congress (House periodic transaction reports) ----------------
TX = re.compile(r"(?<![A-Za-z])(P|S \(partial\)|S|E)\s+(\d{1,2}/\d{1,2}/\d{4})\s+(\d{1,2}/\d{1,2}/\d{4})\s+"
                r"(\$[\d,]+\s*-\s*\$[\d,]+|Over \$[\d,]+|\$[\d,]+ - )")
TICK = re.compile(r"\(([A-Z][A-Z.]{0,5})\)\s*\[(ST|OP)\]")


def parse_ptr(text):
    """Trades in one House PTR (electronic filing text from pdftotext -layout)."""
    trades = []
    # each transaction block ends with a "Filing Status" line ("F      S      :")
    for block in re.split(r"\n\s*F\s+S\s+:", text):
        t = TICK.search(block)
        m = TX.search(block)
        if not t or not m:
            continue
        name = re.sub(r"\s+", " ", block[:t.start()]).strip()
        name = re.sub(r"^.*?(?:Gains >|\$200\?|SP|JT|DC)\s+", "", name)[-80:]
        amt = re.sub(r"\s+", " ", m.group(4)).strip(" -")
        trades.append({"ticker": t.group(1), "asset": t.group(2), "type": m.group(1),
                       "date": m.group(2), "notified": m.group(3), "amount": amt, "name": name})
    return trades


def house_trades(cache_path, days=14, max_new_docs=25):
    """Member stock/option trades filed in the last `days`. Parsed reports are cached by DocID."""
    cache = {}
    try:
        cache = json.loads(Path(cache_path).read_text())
    except Exception:
        pass
    year = date.today().year
    raw = _fetch(f"https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{year}FD.zip", timeout=90)
    if not raw:
        return []
    idx = zipfile.ZipFile(io.BytesIO(raw)).read(f"{year}FD.txt").decode("utf-8", "ignore").splitlines()
    cut = date.today() - timedelta(days=days)
    out, fetched = [], 0
    for line in idx[1:]:
        r = line.split("\t")
        if len(r) < 9 or r[4] != "P":
            continue
        try:
            filed = datetime.strptime(r[7], "%m/%d/%Y").date()
        except ValueError:
            continue
        doc = r[8].strip()
        if filed < cut or not doc.startswith("2"):  # 2xxxxxxx = electronic filing; 9xxxxxx = scanned paper
            continue
        if doc not in cache:
            if fetched >= max_new_docs:
                continue
            fetched += 1
            pdf = _fetch(f"https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/{year}/{doc}.pdf", timeout=60)
            trades = []
            if pdf:
                with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
                    f.write(pdf)
                    f.flush()
                    try:
                        txt = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True,
                                             text=True, timeout=60).stdout
                        trades = parse_ptr(txt)
                    except Exception:
                        trades = []
            cache[doc] = {"member": f"{r[0]} {r[2]} {r[1]}".strip(), "district": r[5], "filed": filed.isoformat(),
                          "trades": trades}
        c = cache[doc]
        for t in c["trades"]:
            out.append(dict(t, member=c["member"], district=c["district"], filed=c["filed"], doc=doc,
                            link=f"https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/{year}/{doc}.pdf"))
    # keep the cache to recent reports
    keep = (date.today() - timedelta(days=60)).isoformat()
    cache = {k: v for k, v in cache.items() if v.get("filed", "") >= keep}
    try:
        Path(cache_path).write_text(json.dumps(cache, indent=1))
    except Exception:
        pass
    return out


def amount_floor(amount):
    m = re.search(r"\$([\d,]+)", amount or "")
    return int(m.group(1).replace(",", "")) if m else 0


MEGA = set("AAPL MSFT NVDA GOOGL GOOG AMZN META TSLA AVGO BRK.B JPM V MA UNH XOM LLY JNJ WMT PG HD COST ORCL "
           "BAC KO PEP ABBV MRK CVX ADBE CRM NFLX AMD CSCO TMO ABT ACN MCD DIS WFC INTC QCOM TXN IBM".split())


def congress_signals(trades, watched, max_age_days=45):
    """Recent purchases worth flagging: options, $50k+, watched names, or a non-megacap bought by 2+ members."""
    cut = date.today() - timedelta(days=max_age_days)

    def recent(t):
        try:
            return datetime.strptime(t["date"], "%m/%d/%Y").date() >= cut
        except ValueError:
            return False
    buys = [t for t in trades if t["type"] == "P" and recent(t)]
    by_ticker = {}
    for t in buys:
        by_ticker.setdefault(t["ticker"], set()).add(t["member"])
    out = []
    for t in buys:
        why = []
        if t["asset"] == "OP":
            why.append("options")
        if amount_floor(t["amount"]) >= 50_001:
            why.append("large")
        if len(by_ticker[t["ticker"]]) >= 2 and t["ticker"] not in MEGA:
            why.append(f"{len(by_ticker[t['ticker']])} members bought")
        if t["ticker"] in watched:
            why.append("on your watchlist")
        if why:
            out.append(dict(t, why=why))
    seen, uniq = set(), []
    for t in out:  # one line per member + ticker + type + date
        k = (t["member"], t["ticker"], t["asset"], t["date"])
        if k not in seen:
            seen.add(k)
            uniq.append(t)
    return uniq


# ---------------- Federal awards sized against market value ----------------
def _norm(name):
    name = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower())
    name = re.sub(r"\b(inc|corp|corporation|co|company|ltd|plc|holdings|group|llc|lp|the|incorporated|limited)\b", " ", name)
    return " ".join(name.split())


def big_awards(ticker_titles, price_fn, days=7, min_usd=2_000_000, min_ratio=0.03):
    """New federal obligations (contracts and grants; USAspending lags a few days) to listed companies worth >= min_ratio of
    the company's market value. ticker_titles: {ticker: (cik, title)} from SEC company_tickers.json."""
    since = (date.today() - timedelta(days=days)).isoformat()
    by_name = {}
    for t, (cik, title) in ticker_titles.items():
        n = _norm(title)
        if len(n) >= 4 and n not in by_name:
            by_name[n] = (t, cik, title)
    results = []
    for codes in (["A", "B", "C", "D"], ["02", "03", "04", "05"]):
        for page in range(1, 6):  # individual obligations (transactions), largest first
            body = json.dumps({"filters": {"award_type_codes": codes, "award_amounts": [{"lower_bound": min_usd}],
                                           "time_period": [{"start_date": since, "end_date": date.today().isoformat()}]},
                               "fields": ["Recipient Name", "Transaction Amount", "Action Date", "Awarding Agency",
                                          "Transaction Description", "generated_internal_id", "internal_id"],
                               "sort": "Transaction Amount", "order": "desc", "limit": 100, "page": page}).encode()
            raw = _fetch("https://api.usaspending.gov/api/v2/search/spending_by_transaction/", data=body,
                         headers={"Content-Type": "application/json"}, timeout=60)
            try:
                d = json.loads(raw) if raw else {}
            except Exception:
                d = {}
            results += d.get("results", [])
            if not (d.get("page_metadata") or {}).get("hasNext"):
                break
    per = {}  # ticker -> summed obligations in the window
    for a in results:
        hit = by_name.get(_norm(a.get("Recipient Name")))
        amt = a.get("Transaction Amount") or 0
        if not hit or amt <= 0:
            continue
        g = per.setdefault(hit[0], {"hit": hit, "amount": 0, "rows": []})
        g["amount"] += amt
        g["rows"].append(a)
    out = []
    for t, g in per.items():
        _, cik, title = g["hit"]
        shares, px = _shares(cik), price_fn(t)
        if not shares or not px:
            continue
        mcap = shares * px
        if g["amount"] / mcap < min_ratio:
            continue
        top = max(g["rows"], key=lambda a: a.get("Transaction Amount") or 0)
        out.append({"key": f"pol:award:{t}:{top.get('generated_internal_id')}:{top.get('Action Date')}",
                    "ticker": t, "title": title, "date": top.get("Action Date"), "amount": g["amount"],
                    "n": len(g["rows"]), "mcap": mcap, "ratio": g["amount"] / mcap,
                    "agency": top.get("Awarding Agency"), "desc": (top.get("Transaction Description") or "")[:140],
                    "link": f"https://www.usaspending.gov/award/{top.get('generated_internal_id')}"})
    return sorted(out, key=lambda x: -x["ratio"])


_SHARES = {}


def _shares(cik):
    """Latest shares outstanding (all classes summed for the latest date), from SEC XBRL."""
    if cik in _SHARES:
        return _SHARES[cik]
    _SHARES[cik] = None
    for tax, concept in (("dei", "EntityCommonStockSharesOutstanding"), ("us-gaap", "CommonStockSharesOutstanding"),
                         ("us-gaap", "WeightedAverageNumberOfSharesOutstandingBasic")):
        raw = _fetch(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{int(cik):010d}/{tax}/{concept}.json", ua=UA_SEC)
        try:
            units = json.loads(raw)["units"]["shares"]
        except Exception:
            continue
        last = max(u["end"] for u in units)
        latest = {}
        for u in units:  # one value per share class (frame/filing) on the latest date
            if u["end"] == last:
                latest[u.get("frame") or u.get("accn")] = u["val"]
        val = max(latest.values()) if tax == "us-gaap" else sum(set(latest.values()))
        if val:
            _SHARES[cik] = val
            break
    return _SHARES[cik]
