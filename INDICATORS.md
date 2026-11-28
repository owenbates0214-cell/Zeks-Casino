# Insider-buying indicators

_As of Fri Nov 27, 2026 close. Prices are from Google Finance. Insider prices come from SEC Form 4 filings._

`monitor.py` checks SEC and FDA filings every hour on weekdays (7 AM to 9 PM ET) and alerts on anything new. Run it yourself with `python3 monitor.py` (full report) or `python3 monitor.py --new-only`.

## Top setups: executives buying, stock still near their price

| Ticker | Who bought | Insider paid | Now | vs insider | Notes |
|---|---|---|---|---|---|
| **UPST** | CEO bought 3 times, co-founder bought | ~$17.20 | $17.58 | +2.2% | Bought right after the Nov 3 guidance cut. Citi upgraded to Buy |
| **GLXY** | CEO (~$15.6M), CFO and a director | ~$11.73 | $11.69 | −0.3% | Down ~53% over the past year. Moves with crypto |
| **LPG** | CEO, $961k | $48.07 | $45.83 | −4.7% | Also a Prime Portfolio pick |
| **PRE** | CEO and CFO | ~$10.00 | $10.06 | +0.6% | Small company |
| **TEAM** | CEO, buying almost daily | ~$140 | $145.95 | +4.2% | Many small buys |

Suggested entries: limit orders near **UPST $17.50** and **GLXY $11.70**. These usually play out over months, not days.

## Fallen below the insider's price (check news first)

| Ticker | Now | vs insider | Notes |
|---|---|---|---|
| DINO | $86.87 | −22% | CEO bought $1.1M at $110.80 |
| KNOP | $9.01 | −28% | Director bought $78M. A drop this big usually means bad news |
| URG | $0.49 | −26% | CFO and VP of Finance bought |

## Already ran up (most of the easy gain is gone)

CRVO +43%, NANO +27%, BORR +23%, COHR +14%, KDK +14%, ASTS +14%, ANAB +10%. The vs-insider figures are against the insider's purchase price.

## Weaker signals

These buyers are funds or 10% owners, not executives, so the buys say less about the business:
- **Saba Capital** in MXF and DXYZ: it buys closed-end funds trading below the value of what they hold
- **Casdin** in LAB and **EcoR1** in ANAB: funds that already hold big stakes
- **SJT**: one 10% holder buying repeatedly

## How to read the signals

- **Strongest:** the CEO or CFO buying on the open market with their own money, especially after a drop, and without a pre-scheduled 10b5-1 trading plan.
- **Cluster:** several insiders buying in the same month.
- **Best entry:** the stock is still at or below the insider's price.
- **Ignore:** stock grants, option exercises, and shares sold to cover taxes.

These come from public filings. They are not guarantees, and insiders can be wrong.
