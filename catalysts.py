"""Forward-dated catalyst extraction from SEC filing text (docs/MARKET_INTELLIGENCE_UPGRADE.md sections 4-5).

Ported from jjack26/Stocks service/marketpilot/intel/filingcatalysts.py (same rules and tests), standalone here:
no MarketPilot imports, state kept in catalysts.json next to this file.

monitor.py only indexed filings (form, date, URL). This module reads the primary document of each new filing and pulls
out sentences that tie a future date to an event: an operational deadline ("expect total projected active hashrate
to increase by November 30, 2026"), an equipment delivery ("expected to be received and placed in service in
December 2026"), a hearing, a shareholder meeting, a debt maturity, a commercial launch. The PWCM rally on
2026-11-30 is the reference case: the date was in a 10-Q accepted 2026-11-16 21:30 UTC, two weeks before the move.

Deterministic on purpose (no model calls): a regex date finder plus keyword rules. Every event keeps the exact
quoted sentence, the filing URL, accession and SEC acceptance time, so a person can check it in seconds.

What an event is NOT: a scheduled announcement, a prediction that the stock moves, or proof of cause. A date the
filing gives only as a month, quarter, half or year is stored as that whole window, never narrowed to one day.
Certainty is what the wording says:
  confirmed    the filing states it as fixed ("is scheduled for", "will be held on", "matures on")
  estimated    management expectation or target ("expect", "anticipate", "target", "plan", "by")
  conditional  depends on something else ("if", "subject to", "in the event")
  inferred     a future date sits next to an event word but the wording gives no commitment
Point in time: an event becomes known at the filing's SEC acceptance time, never earlier.
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import re
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone


PROVIDER = "sec_edgar"
EVIDENCE_CLASS = "VERIFIED_PRIMARY_SOURCE"  # text comes straight from the filing on sec.gov

# Forms whose text is read. Ownership XML (Forms 3/4/5) is handled by insiders.py; 13F tables carry no dates of events.
TEXT_FORMS = {"8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "6-K", "20-F", "40-F", "DEF 14A", "PRE 14A",
              "DEFA14A", "S-1", "S-1/A", "S-3", "S-3/A", "F-1", "F-3", "424B3", "424B4", "424B5",
              "SC 13D", "SC 13D/A", "SCHEDULE 13D", "SCHEDULE 13D/A", "SC TO-T", "SC 14D9", "DEFM14A", "425"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS catalyst_events (
  id TEXT PRIMARY KEY, symbol TEXT NOT NULL, cik INTEGER, company TEXT, form TEXT, accession TEXT, url TEXT,
  accepted_at TEXT, retrieved_at TEXT NOT NULL, section TEXT, quote TEXT NOT NULL, category TEXT NOT NULL,
  certainty TEXT NOT NULL, precision TEXT NOT NULL, window_start TEXT NOT NULL, window_end TEXT NOT NULL,
  date_text TEXT NOT NULL, context TEXT, evidence_class TEXT NOT NULL, status TEXT, market_reaction TEXT, notes TEXT);
CREATE INDEX IF NOT EXISTS catalyst_events_window ON catalyst_events(window_end, window_start);
CREATE INDEX IF NOT EXISTS catalyst_events_symbol ON catalyst_events(symbol);
CREATE TABLE IF NOT EXISTS catalyst_parsed (accession TEXT PRIMARY KEY, symbol TEXT, parsed_at TEXT NOT NULL,
  events INTEGER NOT NULL, error TEXT);
"""

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
_MON = r"(January|February|March|April|May|June|July|August|September|October|November|December)"
_ABBR = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10,
         "nov": 11, "dec": 12}
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "1st": 1, "2nd": 2, "3rd": 3, "4th": 4}

# (regex, precision). Order matters: the most specific pattern claims the text first.
DATE_PATTERNS = [
    (re.compile(rf"\b{_MON}\s+(\d{{1,2}}),?\s+(20\d\d)\b", re.I), "day"),
    (re.compile(r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\.\s+(\d{1,2}),?\s+(20\d\d)\b", re.I), "day_abbr"),
    (re.compile(rf"\b(early|mid|late)[- ]{_MON}(?:,?\s+(20\d\d))?\b", re.I), "part_month"),
    (re.compile(rf"\b(?:the\s+)?(first|second|third|fourth|1st|2nd|3rd|4th)\s+quarter\s+(?:of\s+)?(?:(?:fiscal|calendar)\s+(?:year\s+)?)?(20\d\d)\b", re.I), "quarter"),
    (re.compile(r"\bQ([1-4])\s*(?:FY\s*)?'?(20\d\d|\d\d)\b", re.I), "quarter_q"),
    (re.compile(r"\b(?:the\s+)?(first|second)\s+half\s+(?:of\s+)?(20\d\d)\b", re.I), "half"),
    (re.compile(r"\b([12])H\s*'?(20\d\d|\d\d)\b", re.I), "half_h"),
    (re.compile(r"\b(?:end|close)\s+of\s+(?:the\s+)?(?:calendar\s+|fiscal\s+)?(?:year\s+)?(20\d\d)\b", re.I), "year_end"),
    (re.compile(rf"\b{_MON}\s+(20\d\d)\b", re.I), "month"),
]

# A sentence needs one of these event words to count (a date alone is usually a reporting period or a citation).
CATEGORIES = [
    ("mining_capacity", r"hash ?rate|EH/s|PH/s|miners?\b|mining (machines|equipment|capacity|fleet)|antminer|whatsminer"),
    ("energization", r"energi[sz]|interconnect|substation|megawatt|\bMW\b|power capacity|data cent(er|re)"),
    ("shareholder_meeting", r"(annual|special) meeting|stockholders?['] meeting|record date|stockholder proposals?|"
                            r"proxy (statement|materials)|notice of (the )?proposal"),
    ("deployment", r"plac(e|ed|ing) (them |it )?in(to)? service|deploy|install|delivered|delivery|be received|ship(ment|ped|ping)"),
    ("construction", r"construction|complet(e|ion) of (the )?(facility|plant|site|build)|commissioning"),
    ("regulatory_fda", r"\bPDUFA\b|\bFDA\b|\bNDA\b|\bBLA\b|510\(k\)|premarket|clinical (trial|data|results)|topline|readout|"
                       r"(regulatory|marketing) (approval|authori[sz]ation)"),
    ("listing_compliance", r"Nasdaq|NYSE|listing (rule|requirement|standard)|minimum bid|delist|hearing|Panel|compliance period"),
    ("reverse_split", r"reverse (stock )?split"),
    ("debt_maturity", r"matur(e|es|ity|ities)|repay|due (on|in)|principal (payment|amount)|balloon"),
    ("financing", r"offering|warrants?|convertible|conversion price|at[- ]the[- ]market|\bATM\b|registered direct|private placement|tranche"),
    ("merger_acquisition", r"merger|acqui(re|sition)|business combination|tender offer|closing of the (transaction|merger|acquisition)"),
    ("commercial_launch", r"launch|commerciali[sz]|general availability|first (sales|shipments|revenue)|go[- ]live|(commence|begin|start)\w* (commercial )?(operations|production)|commercial operations"),
    ("contract", r"contract|award(ed)?|purchase order|customer|agreement (commences|begins|term)"),
    ("guidance", r"guidance|outlook|expect(s|ed)? (revenue|production|output)|targets? (of|to reach)"),
    ("production", r"production|capacity|output|manufactur"),
]
_CAT = [(c, re.compile(p, re.I)) for c, p in CATEGORIES]

CONFIRMED = re.compile(r"\b(is|are|was|has been) scheduled (for|to)|will be held|is set (for|to)|matures? on|"
                       r"(is|are) due on|effective (as of|on)|expires? on|hearing (is|has been) scheduled|"
                       r"set a hearing|record date (is|of)", re.I)
CONDITIONAL = re.compile(r"\b(if|unless|subject to|in the event|provided that|contingent (up)?on|assuming)\b", re.I)
# Stems take any ending ("expect" also matches "expected", "expects"): a trailing \b after a stem missed "expected".
ESTIMATED = re.compile(r"\b(expect\w*|anticipat\w*|target\w*|plan(s|ned|ning)?|intend\w*|estimat\w*|project(ed|s)|"
                       r"aim(s|ed)?|goal|believe\w*|seek\w*|on track|should|by)\b", re.I)
FUTURE = re.compile(r"\b(will|shall|expect\w*|anticipat\w*|target\w*|plan(s|ned|ning)?|intend\w*|estimat\w*|"
                    r"scheduled|upcoming|future|projected|on or (about|before)|no later than|by|due|deadline|matur\w*)\b",
                    re.I)
# Press-release datelines ("MIGDAL HAEMEK, Israel, December 1, 2026 – Tower ... announced") date the release, not an event
DATELINE = re.compile(rf"^[A-Z][A-Za-z .,'-]{{2,60}},\s+{_MON}\s+\d{{1,2}},\s+20\d\d\s*[–—-]\s", re.I)
SUPERSEDED = re.compile(r"\b(extended|postponed|deferred|amended|moved|rescheduled|delayed)\s+(to|until)\b", re.I)
# Accounting-standard boilerplate and citation dates: future-dated, but never a company catalyst.
BOILERPLATE = re.compile(r"\bASU\b|Accounting Standards Update|effective for (annual|interim|fiscal)|"
                         r"(fiscal years|reporting periods|interim periods) beginning after|early adoption|"
                         r"forward-looking statements|Private Securities Litigation Reform Act|"
                         r"incorporated (herein )?by reference|Exhibit \d", re.I)
_SECTION = re.compile(r"(Item\s+\d+\.\d+[A-Z]?[^.]{0,80}?(?=\.|\s{2}|$)|Item\s+\d+[A-Z]?\.\s+[A-Z][^.]{0,60}|"
                      r"Note\s+\d+\.?\s+[A-Z][A-Za-z ,&\-]{2,60}|Subsequent Events|Liquidity and Capital Resources|"
                      r"Recent Developments|Risk Factors|Management.s Discussion)", re.I)


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", ". ", raw)
    text = _html.unescape(re.sub(r"<[^>]+>", " ", raw))
    text = text.replace("\xa0", " ").replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip()


def sentences(text: str) -> list[tuple[int, str]]:
    """(offset, sentence). Splits on '. ' etc. but not inside 'No.', 'Inc.', 'U.S.' or decimals."""
    out, start = [], 0
    for m in re.finditer(r"(?<!\b[A-Z])(?<!\bNo)(?<!\bInc)(?<!\bCorp)(?<!\bLtd)(?<!\bCo)(?<!\bU\.S)[.!?;]\s+(?=[A-Z(\"•])", text):
        s = text[start:m.end()].strip()
        if s:
            out.append((start, s))
        start = m.end()
    if text[start:].strip():
        out.append((start, text[start:].strip()))
    return out


def _yy(y: str) -> int:
    y = int(y)
    return y + 2000 if y < 100 else y


def _window(kind: str, m: re.Match) -> tuple[date, date, str] | None:
    g = m.groups()
    try:
        if kind == "day":
            d = date(int(g[2]), MONTHS[g[0].lower()], int(g[1]))
            return d, d, "day"
        if kind == "day_abbr":
            d = date(int(g[2]), _ABBR[g[0].lower().rstrip(".")], int(g[1]))
            return d, d, "day"
        if kind == "part_month":
            if not g[2]:
                return None  # "mid-December" without a year: resolved later against the filing date
            y, mo = int(g[2]), MONTHS[g[1].lower()]
            last = monthrange(y, mo)[1]
            a, b = {"early": (1, 10), "mid": (11, 20), "late": (21, last)}[g[0].lower()]
            return date(y, mo, a), date(y, mo, b), f"{g[0].lower()}_month"
        if kind in ("quarter", "quarter_q"):
            q = _ORD[g[0].lower()] if kind == "quarter" else int(g[0])
            y = _yy(g[1])
            return date(y, 3 * q - 2, 1), date(y, 3 * q, monthrange(y, 3 * q)[1]), "quarter"
        if kind in ("half", "half_h"):
            h = (1 if g[0].lower() in ("first", "1") else 2)
            y = _yy(g[1])
            return (date(y, 1, 1), date(y, 6, 30), "half") if h == 1 else (date(y, 7, 1), date(y, 12, 31), "half")
        if kind == "year_end":
            y = int(g[0])
            return date(y, 10, 1), date(y, 12, 31), "year_end"
        if kind == "month":
            y, mo = int(g[1]), MONTHS[g[0].lower()]
            return date(y, mo, 1), date(y, mo, monthrange(y, mo)[1]), "month"
    except (ValueError, KeyError):
        return None
    return None


def _yearless_part_month(sent: str, filed: date) -> list[tuple[date, date, str, str]]:
    """'mid-December' with no year: the next such month on or after the filing date."""
    out = []
    for m in re.finditer(rf"\b(early|mid|late)[- ]{_MON}\b(?!,?\s+20\d\d)", sent, re.I):
        mo = MONTHS[m.group(2).lower()]
        y = filed.year + (1 if mo < filed.month else 0)
        last = monthrange(y, mo)[1]
        a, b = {"early": (1, 10), "mid": (11, 20), "late": (21, last)}[m.group(1).lower()]
        out.append((date(y, mo, a), date(y, mo, b), f"{m.group(1).lower()}_month", m.group(0)))
    return out


def find_dates(sent: str, filed: date) -> list[tuple[date, date, str, str]]:
    found, taken = [], []
    for rx, kind in DATE_PATTERNS:
        for m in rx.finditer(sent):
            if any(a <= m.start() < b for a, b in taken):
                continue
            w = _window(kind, m)
            if w:
                taken.append((m.start(), m.end()))
                found.append((*w, m.group(0)))
    found += _yearless_part_month(sent, filed)
    return found


def classify(sent: str) -> tuple[str | None, str]:
    cat = next((c for c, rx in _CAT if rx.search(sent)), None)
    if CONDITIONAL.search(sent):
        certainty = "conditional"
    elif CONFIRMED.search(sent):
        certainty = "confirmed"
    elif ESTIMATED.search(sent):
        certainty = "estimated"
    else:
        certainty = "inferred"
    return cat, certainty


def _parse_at(raw) -> datetime | None:
    if not raw:
        return None
    try:
        d = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def extract(text: str, *, symbol: str, filed: str, accepted: str | None = None, form: str = "", cik: int | None = None,
            accession: str = "", url: str = "", company: str | None = None) -> list[dict]:
    """Forward-dated events in one filing's text. Only windows ending on or after the filing date count: a past date
    in a filing describes history, not an upcoming catalyst."""
    filed_d = date.fromisoformat(filed[:10])
    sections = [(m.start(), m.group(0).strip()[:90]) for m in _SECTION.finditer(text)]
    events, seen = [], set()
    sents = sentences(text)
    for i, (off, sent) in enumerate(sents):
        if len(sent) < 30 or len(sent) > 1500 or BOILERPLATE.search(sent) or DATELINE.search(sent):
            continue
        dates = find_dates(sent, filed_d)
        moved = SUPERSEDED.search(sent)
        if moved and len(dates) > 1:  # "was to mature on X and was extended to Y": only Y is still a future event
            after = [d for d in dates if sent.find(d[3]) > moved.start()]
            dates = after or dates
        dates = [d for d in dates if d[1] >= filed_d]
        if not dates or not FUTURE.search(sent):
            continue
        cat, certainty = classify(sent)
        if cat is None:
            continue
        section = next((s for p, s in reversed(sections) if p <= off), None)
        quote = sent if len(sent) <= 600 else sent[:597] + "..."
        prev = sents[i - 1][1] if i else ""
        context = prev if len(prev) <= 400 else "..." + prev[-397:]
        norm = re.sub(r"[\s.\d]+$", "", sent).lower()  # 10-Qs repeat a sentence (MD&A and notes), page numbers differ
        for a, b, precision, raw in dates:
            fid = hashlib.sha256(json.dumps([cik or symbol, accession, norm, a.isoformat(), b.isoformat()]).encode()
                                 ).hexdigest()[:24]
            if fid in seen:
                continue
            seen.add(fid)
            events.append({"id": fid, "symbol": symbol, "cik": cik, "company": company, "form": form,
                           "accession": accession, "url": url, "accepted_at": accepted or filed, "section": section,
                           "quote": quote, "context": context, "category": cat, "certainty": certainty, "precision": precision,
                           "window_start": a.isoformat(), "window_end": b.isoformat(), "date_text": raw,
                           "evidence_class": EVIDENCE_CLASS})
    return events


# ---- storage (catalysts.json), calendar ----------------------------------------------------------------------------
def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load(path) -> dict:
    try:
        d = json.loads(open(path, encoding="utf-8").read())
    except Exception:
        d = {}
    d.setdefault("events", {})
    d.setdefault("parsed", {})
    return d


def store(path, db: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=1, sort_keys=True)


def save(db: dict, events: list[dict]) -> list[dict]:
    """Add events; returns the ones not seen before."""
    new = []
    for e in events:
        if e["id"] not in db["events"]:
            db["events"][e["id"]] = {**e, "retrieved_at": utcnow()}
            new.append(e)
    return new


CERTAINTY_RANK = {"confirmed": 3, "estimated": 2, "conditional": 1, "inferred": 0}
PRECISION_RANK = {"day": 4, "range": 3, "early_month": 3, "mid_month": 3, "late_month": 3, "month": 2, "quarter": 1,
                  "year_end": 1, "half": 0}
WATCH_BUCKETS = [(0, "event window open"), (1, "1 day"), (3, "3 days"), (7, "7 days"), (14, "14 days"),
                 (30, "30 days")]


def watch_level(e: dict, today: date) -> dict:
    """How closely to watch a symbol for this event today (handoff section 5: 30/14/7/3/1 days, event day, after).
    Imprecise or unconfirmed dates get lower intensity, never a narrower window."""
    a, b = date.fromisoformat(e["window_start"]), date.fromisoformat(e["window_end"])
    if b < today:
        return {"bucket": "passed", "daysUntil": (a - today).days, "intensity": 0}
    days = max(0, (a - today).days)
    bucket = "event window open" if a <= today <= b else next((n for d, n in WATCH_BUCKETS if days <= d), "later")
    base = {"event window open": 5, "1 day": 5, "3 days": 4, "7 days": 3, "14 days": 2, "30 days": 1}.get(bucket, 0)
    quality = CERTAINTY_RANK.get(e["certainty"], 0) + PRECISION_RANK.get(e["precision"], 0)
    return {"bucket": bucket, "daysUntil": days, "intensity": round(base * (0.5 + quality / 14), 2)}


def calendar(db: dict, now: datetime, *, horizon_days: int = 30, symbols=None, include_passed_days: int = 3) -> list[dict]:
    """Events overlapping [today - include_passed_days, today + horizon_days] that were public at `now`."""
    today = now.date()
    lo, hi = today - timedelta(days=include_passed_days), today + timedelta(days=horizon_days)
    out = []
    for e in db["events"].values():
        if symbols and e["symbol"] not in symbols:
            continue
        if date.fromisoformat(e["window_end"]) < lo or date.fromisoformat(e["window_start"]) > hi:
            continue
        acc = _parse_at(e.get("accepted_at"))
        if acc and acc > now:
            continue
        out.append({**e, "watch": watch_level(e, today)})
    out.sort(key=lambda e: (-e["watch"]["intensity"], e["window_start"]))
    return out


def refresh(db: dict, fetch, filings_by_symbol: dict, ciks: dict, *, max_docs: int = 25) -> dict:
    """Read each not-yet-parsed text filing once (newest first, at most max_docs per run) with fetch(url) -> str.
    Returns new events, count parsed, backlog left and errors. One bad document never stops the run."""
    queue = [(sym, f) for sym, fl in filings_by_symbol.items() for f in fl
             if f.get("form") in TEXT_FORMS and f.get("accession") not in db["parsed"]]
    queue.sort(key=lambda x: x[1].get("accepted") or x[1].get("filed") or "", reverse=True)
    new, parsed, errors = [], 0, {}
    for sym, f in queue[:max_docs]:
        try:
            raw = fetch(f["url"])
            if raw is None:
                raise ValueError("no document")
            raw = raw.decode("utf-8", "ignore") if isinstance(raw, (bytes, bytearray)) else raw
            ev = extract(html_to_text(raw), symbol=sym, filed=f["filed"], accepted=f.get("accepted"), form=f["form"],
                         cik=ciks.get(sym), accession=f["accession"], url=f["url"])
            new += save(db, ev)
            db["parsed"][f["accession"]] = {"symbol": sym, "at": utcnow(), "events": len(ev)}
            parsed += 1
        except Exception as e:
            errors[f"{sym}:{f.get('accession')}"] = f"{type(e).__name__}: {e}"[:200]
    return {"new": new, "parsed": parsed, "pending": max(0, len(queue) - max_docs), "errors": errors}
