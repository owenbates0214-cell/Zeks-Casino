# Market intelligence: status and verified research

Requirements: [MARKET_INTELLIGENCE_UPGRADE.md](MARKET_INTELLIGENCE_UPGRADE.md). This file records what is actually
built, what was verified, and what is blocked. Updated 2026-11-30.

## What exists (and runs hourly)

`monitor.py` runs on a schedule (cloud scheduled task, weekdays 7:17-21:17 ET; `windows/` sets up the same on a PC).
It writes `reports/latest.md`, keeps alert de-duplication in `state.json` and sends alerts: push notification to
Jonathan, email to Owen.

| Handoff section | Status | Where |
|---|---|---|
| 4 SEC intelligence | **Partly built.** Form 4 insiders, 13D activist stakes (watched names plus all new originals market-wide), filing index for 8-K/10-Q/10-K/6-K/proxies/S-1/424B. **Filing text is now read** for forward-dated events | `monitor.py`, `catalysts.py` |
| 5 Catalyst calendar | **Built (filing-derived).** Dated events with exact quote, accession, acceptance time, certainty (confirmed/estimated/conditional/inferred) and date window; watch buckets 30/14/7/3/1 days and window open. No earnings/Fed/macro calendar yet | `catalysts.py`, `catalysts.json` |
| 6-7 Options | **Not built. Blocked:** no options data source (see Blockers) | - |
| 8-9 Insiders | Built: open-market buys and sales, clusters, C-suite, 10b5-1 flag, latest buy vs current price, split guard. **Form 144 (proposed-sale notices) now scanned market-wide** — early warning before the Form 4 sale; kept if ≥ `form144_min_usd` (default $5M) or on a watched name (any size). Issuer CIK→ticker mapped from company_tickers | `monitor.py` |
| 10 Political / government | Partly: USAspending awards and Google News government headlines for quantum names. No congressional trade feed in this repo | `monitor.py` |
| 11 Institutional | Partly: 13D (activist). 13G/13F not parsed. **Connected-people tracker added**: named individuals/entities (billionaires, activists) in `watchlist.json → connected_people` are followed by their SEC reporting-owner CIK — every recent Form 4 open-market buy (+ large sells) across all issuers, watched or not | `monitor.py` |
| 12 BTC / MSTR | Not built as a subsystem; MSTR is on the watchlist | - |
| 15 Abnormal trading | **Not built. Blocked:** no volume feed (Alpaca keys 401 in the cloud; Yahoo daily bars now allowed) | - |
| 16 Sudden-move investigation | **Built (first version):** any watched stock moving ≥15% today is checked automatically for SEC filings in the last 3 days, filing-stated milestones within ±3 days, insider buys and 90-day risk flags (delisting notice, reverse split, offering, late filing, bankruptcy). Says "cause unknown" when nothing matches. News, volume and short interest are not yet checked automatically | `monitor.py` |
| Indicators | RSI/MACD and MarketPilot technical panel on daily bars (other session's work) | `indicators.py` |
| 17-23 Fusion, scoring, adversarial review, backtests, missed-move reviews | Not built | - |
| 26 Notifications | Push (Jonathan) and email (Owen) through the scheduled task, de-duplicated by `state.json` fingerprints. Telegram not set up | scheduled task |
| 27 Dashboard | `web/` dashboard exists for bot P&L (other session). Intelligence panels not built | `web/` |

## IPO watch (added 2026-11-30)

ANT (Anthropic, IPO Nov 19 at $83) and SPCX (SpaceX, IPO June 12 at $135) are on the watchlist. Lock-up expiries are
hand-entered in `watchlist.json` → `manual_catalysts` because prospectuses state them only as "180 days after": SPCX about
Dec 8-9, 2026; ANT about mid-May 2027 (co-founders and some holders longer). ANT's Nov 20 Form 4 trades at exactly $83
(Amodei sales ~$280M each, director purchase ~$5M) were IPO transactions, not open-market signals.

## PWCM case study (verified 2026-11-30 against SEC filings)

- **Nov 30 milestone: true.** 10-Q accepted 2026-11-16 21:30 UTC (acc. 0001640384-26-000019): "We are in the process of placing more efficient machines into both locations and expect total projected active hashrate to increase by November 30, 2026." That is a deadline estimate, not a scheduled announcement.
- **600 Antminer S21++** ordered Oct 26 (~$1.0M), "expected to be received and placed in service in December 2026" (the filing says December, not mid-December).
- **Figures at Sept 30:** 63.8 BTC (fair value $5.35M); total liabilities $3.67M; long-term note $1.25M (extended to Dec 31, 2027); 2,535,061 shares outstanding. The 10-Q contains a going-concern discussion, and an at-the-market share sale program (Maxim Group) is active.
- **Listing:** a Nasdaq Staff Delisting Determination arrived Nov 20 (8-K item 3.01, filed Nov 25). No compliance period applies because of the July 13, 2026 1:25 reverse split. The company will request a Panel hearing. Stockholders approved a further 1:2 to 1:10 split on Nov 17.
- **Cause of the Nov 30 +36-38% move: unknown.** No new filing; the milestone is a timing match only.
- **Detection:** with `catalysts.py`, the Nov 30 target appears from Nov 16 21:30 UTC onward, in the 14-day bucket on Nov 17 and the 3-day bucket on Nov 27 (tests: `tests/test_catalysts.py`). Missing piece: an abnormal-volume trigger before the date.

## Same-day lead: post-quantum security rally (Nov 30)

The move checker flagged **LAES +38%** and **ARQQ +30%** with no company filings. Secondary sources (TipRanks,
GuruFocus, Tickeron, Kalkine) describe a sector-wide move on unconfirmed online rumours that AI could weaken RSA
encryption, and say no such result has been confirmed. WISeQey, Wecan and SEALSQ also issued a joint post-quantum
press release that morning. Class: CORROBORATED SECONDARY (that the move happened), UNVERIFIED (the cause).

## Insider and ownership leads (Form 4 / 13D/G on sec.gov)

| Lead | Finding |
|---|---|
| LAB / Casdin | Larger than reported: 5.44M sh, $3.25M (Nov 19-27), pre-split; LAB did a 1-for-35 reverse split effective Nov 30 (Treeline merger) |
| BETA / Stone | 100k sh, $1.60M (Nov 24-27); four other insiders sold ~$15.1M (Oct 15 to Nov 25) |
| GNL / Monahan | True ($64,990, Nov 27); part of an 8-insider cluster (~$700k) |
| IPWR / Somo (CEO) | True: 35k sh, $59,500, Nov 20 |
| PDYN / Young | True: 12k sh, $27,433; CEO bought $56k; three officers sold $65k |
| CTSO | ~$500k across 7 insiders on Nov 20 (CEO $355k) |
| PRE | True: $1.26M across CEO, CFO and IM8 CFO |
| COHR | Director Pagliuca $49.9M (Nov 20-24) plus CEO $997k |
| GLXY | CEO Novogratz $15.7M (not ~$1M), CFO $268k, director $370k |
| KEYS | CEO sale $3.85M true (Nov 25); 10b5-1 status unconfirmed from the parsed XML |
| BOLT / Deep Track | True: SCHEDULE 13G, 5.15% (event Nov 25, filed Nov 30). Passive filing |
| BTDR / Tether | 17.9% (41.4M Class A shares), SCHEDULE 13D/A filed Nov 27 |
| USAR | 13G filed Nov 10; $10.47M figure unverified |
| MSTR | 8-K Nov 30: 1,195 BTC for $71.5M; 852,500 BTC held, average cost $75,424. MSCI removal at the Nov 30 close: corroborated by secondary sources only |
| Options leads (NVDA, SNDK, MU, INTC, QCOM, MCHP, MRNA, ANT, UMC, GOOGL) | **All UNVERIFIED**: no options data source |

## Blockers

- **Options data:** none connected. Options: Alpaca options snapshots (free, indicative; needs working keys) or a
  paid flow vendor whose licence allows automated use.
- **Volume / intraday:** the cloud Alpaca keys return 401 (each host has only one of the two key headers). Yahoo daily
  bars are now allowed in the cloud environment (daily only).
- **Email to Jonathan's own address:** blocked by a privacy plugin in the cloud session; Owen's email works.

## Next steps (highest impact first)

1. Volume-before-catalyst trigger: compare daily volume (Yahoo) with its 20-day baseline for names in the 7/3/1-day buckets.
2. Add news headlines to the move investigation (Google News RSS for the ticker, last 24 hours).
3. Earnings and macro calendar entries alongside filing-derived dates.
4. Score and rank: separate evidence quality, direction and risk; never let upside override weak evidence.

## Policy radar (added 2026-12-02)

`policy_radar.py`, run inside every `monitor.py` pass, looks for government actions before they show up in prices:

- **White House presidential actions** and **Federal Register** presidential documents plus significant rules and proposed rules,
  tagged with policy themes (quantum, nuclear, critical minerals, drones, space, crypto, semiconductors, AI/grid, drug pricing,
  tariffs, oil/LNG, cannabis, housing finance, shipping) and the listed companies most exposed to each theme. The theme map in
  `THEMES` is a starting list of obvious names, not research.
- **Congress trades**: House Clerk periodic transaction reports (electronic filings, parsed with `pdftotext`; parsed reports cached in
  `policy_cache.json`). Flags purchases from the last 45 days that are options, $50k+, on the watchlist, or a non-megacap bought by 2+
  members. Senate eFD requires accepting terms in a browser session and is not parsed. Disclosures arrive up to 45 days after the trade.
- **Contract size vs market value**: USAspending obligations over the last 7 days (largest 500 contract and 500 grant transactions),
  matched to SEC company names, summed per company and flagged at 3%+ of market value (price × XBRL shares outstanding).
  USAspending lags a few days behind the award itself.

Blocked: defense.gov daily contract announcements return 403 to automated clients (Akamai). Network hosts added to the cloud
environment: www.federalregister.gov, www.whitehouse.gov, disclosures-clerk.house.gov (plus www.defense.gov and efdsearch.senate.gov, unused).
