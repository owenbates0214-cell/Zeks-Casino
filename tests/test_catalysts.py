"""Forward-dated catalyst extraction from SEC filing text (catalysts.py, ported from jjack26/Stocks). Fixture sentences are quoted
from PowerCompute (PWCM) filings: the 10-Q accepted 2026-11-16 21:30 UTC (accession 0001640384-26-000019) that set
the 2026-11-30 hashrate target, and the DEF 14A of 2026-10-21. All network access is faked."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import catalysts as fc  # noqa: E402

TENQ = """<html><body><p>Note 1. Organization. We currently have installed Antminer machines which have a total
projected active hashrate of 202 PH. We are in the process of placing more efficient machines into both locations and
expect total projected active hashrate to increase by November 30, 2026.</p>
<p>Recently Issued Accounting Pronouncements. ASU 2024-03 is effective for annual reporting periods beginning after
December 15, 2026, and interim periods within fiscal years beginning after December 15, 2027.</p>
<p>Note 9. Subsequent Events. On October 26, 2026, the Company placed an order for 600 Antminer S21++ mining machines
for approximately $ 1.0 million which was paid in November 2026. This equipment is expected to be received and placed
in service in December 2026.</p>
<p>The note was to mature on December 31, 2026 and was extended to December 31, 2027 under the Fourth Amendment.</p>
<p>The Reverse Stock Split became effective at 12:01 a.m. Eastern Time on July 13, 2026.</p>
<p>We expect to begin commercial operations in the second half of 2027 if financing is obtained.</p>
<p>Management expects first shipments to customers in mid-January.</p>
</body></html>"""
KW = dict(symbol="PWCM", filed="2026-11-16", accepted="2026-11-16T21:30:00Z", form="10-Q", cik=1640384,
          accession="0001640384-26-000019", url="https://www.sec.gov/Archives/edgar/data/1640384/000164038426000019/lmfa-20260930.htm")


def events():
    return fc.extract(fc.html_to_text(TENQ), **KW)


def by_window(evs, start):
    return [e for e in evs if e["window_start"] == start]


def test_pwcm_hashrate_deadline_is_extracted_with_provenance():
    e = by_window(events(), "2026-11-30")
    assert len(e) == 1
    e = e[0]
    assert e["category"] == "mining_capacity" and e["certainty"] == "estimated" and e["precision"] == "day"
    assert "expect total projected active hashrate to increase by November 30, 2026" in e["quote"]
    assert e["accession"] == KW["accession"] and e["url"] == KW["url"] and e["accepted_at"] == KW["accepted"]
    assert e["evidence_class"] == "VERIFIED_PRIMARY_SOURCE" and e["section"].startswith("Note 1")


def test_month_only_date_keeps_the_whole_month_and_context():
    e = by_window(events(), "2026-12-01")
    assert len(e) == 1 and e[0]["window_end"] == "2026-12-31" and e[0]["precision"] == "month"
    assert e[0]["category"] == "deployment" and e[0]["certainty"] == "estimated"
    assert "600 Antminer S21++" in e[0]["context"]  # "This equipment" is explained by the previous sentence


def test_boilerplate_past_dates_superseded_dates_are_dropped():
    evs = events()
    assert not [e for e in evs if "ASU" in e["quote"]]               # accounting-standard effective dates
    assert not [e for e in evs if "July 13, 2026" in e["date_text"]]  # history, before the filing date
    mat = [e for e in evs if "Fourth Amendment" in e["quote"]]
    assert [e["window_start"] for e in mat] == ["2027-12-31"]          # extended maturity replaces the old one


def test_half_year_conditional_and_yearless_part_month():
    evs = events()
    h = by_window(evs, "2027-07-01")
    assert h and h[0]["window_end"] == "2027-12-31" and h[0]["precision"] == "half" and h[0]["certainty"] == "conditional"
    m = by_window(evs, "2027-01-11")  # mid-January after a November filing is next January, 11th-20th
    assert m and m[0]["window_end"] == "2027-01-20" and m[0]["precision"] == "mid_month"


def test_calendar_is_point_in_time_and_escalates_toward_the_date(tmp_path):
    db = fc.load(tmp_path / "c.json")
    assert len(fc.save(db, events())) >= 4
    assert fc.save(db, events()) == []  # same filing read twice: no duplicates
    fc.store(tmp_path / "c.json", db)
    db = fc.load(tmp_path / "c.json")
    assert fc.calendar(db, datetime(2026, 11, 16, 20, tzinfo=timezone.utc)) == []  # accepted 21:30 UTC
    nov17 = {e["window_start"]: e for e in fc.calendar(db, datetime(2026, 11, 17, 15, tzinfo=timezone.utc))}
    assert nov17["2026-11-30"]["watch"]["bucket"] == "14 days"
    nov27 = {e["window_start"]: e for e in fc.calendar(db, datetime(2026, 11, 27, 15, tzinfo=timezone.utc))}
    assert nov27["2026-11-30"]["watch"]["bucket"] == "3 days"
    assert nov27["2026-11-30"]["watch"]["intensity"] > nov17["2026-11-30"]["watch"]["intensity"]
    nov30 = {e["window_start"]: e for e in fc.calendar(db, datetime(2026, 11, 30, 15, tzinfo=timezone.utc))}
    assert nov30["2026-11-30"]["watch"]["bucket"] == "event window open"


def test_refresh_reads_each_filing_once_newest_first_and_skips_form4(tmp_path):
    calls = []

    def fetch(url):
        calls.append(url)
        return TENQ.encode()
    db = fc.load(tmp_path / "c.json")
    filings = {"PWCM": [{"form": "10-Q", "accession": KW["accession"], "filed": KW["filed"], "accepted": KW["accepted"],
                         "url": KW["url"]},
                        {"form": "4", "accession": "x-4", "filed": "2026-11-15", "url": "https://x/4.xml"},
                        {"form": "8-K", "accession": "x-8k", "filed": "2026-11-10", "url": "https://x/8k.htm"}]}
    out = fc.refresh(db, fetch, filings, {"PWCM": 1640384}, max_docs=1)
    assert out["parsed"] == 1 and out["pending"] == 1 and calls == [KW["url"]]
    assert any(e["window_start"] == "2026-11-30" for e in out["new"])
    out2 = fc.refresh(db, fetch, filings, {"PWCM": 1640384}, max_docs=5)
    assert out2["parsed"] == 1 and calls == [KW["url"], "https://x/8k.htm"]
    bad = fc.refresh(db, lambda u: None, {"X": [{"form": "8-K", "accession": "y", "filed": "2026-11-01",
                                                 "url": "u"}]}, {}, max_docs=5)
    assert bad["parsed"] == 0 and bad["errors"]  # a failed document is recorded and retried next run
