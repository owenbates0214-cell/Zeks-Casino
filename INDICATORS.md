# Insider-buying indicators

_As of Fri Nov 27, 2026 close. Prices are from Google Finance. Insider prices come from SEC Form 4 filings. RSI and MACD use daily closes from Yahoo Finance._

`monitor.py` checks SEC and FDA filings every hour on weekdays (7 AM to 9 PM ET) and alerts on anything new. Run it yourself with `python3 monitor.py` (full report) or `python3 monitor.py --new-only`.

## Top setups: executives buying, stock still near their price

| Ticker | Who bought | Insider paid | Now | vs insider | RSI(14) | MACD | Notes |
|---|---|---|---|---|---|---|---|
| **UPST** | CEO bought 3 times, co-founder bought | ~$17.20 | $17.58 | +2.2% | 37 | bearish, turning up | Bought right after the Nov 3 guidance cut. Citi upgraded to Buy |
| **GLXY** | CEO (~$15.6M), CFO and a director | ~$11.73 | $11.69 | −0.3% | 38 | bearish cross 4d ago | Down ~53% over the past year. Moves with crypto |
| **LPG** | CEO, $961k | $48.07 | $45.83 | −4.7% | 38 | **bullish cross 1d ago** | Also a Prime Portfolio pick |
| **PRE** | CEO and CFO | ~$10.00 | $10.06 | +0.6% | **29 oversold** | bearish cross 6d ago | Small company |
| **TEAM** | CEO, buying almost daily | ~$140 | $145.95 | +4.2% | 36 | **bullish cross today** | Many small buys |

Suggested entries: limit orders near **UPST $17.50** and **GLXY $11.70**. These usually play out over months, not days.

## Fallen below the insider's price (check news first)

| Ticker | Now | vs insider | RSI(14) | MACD | Notes |
|---|---|---|---|---|---|
| DINO | $86.87 | −22% | **27 oversold** | bearish, turning up | CEO bought $1.1M at $110.80 |
| KNOP | $9.01 | −28% | 50 | bullish cross 2d ago | Director bought $78M. A drop this big usually means bad news |
| URG | $0.49 | −26% | 31 | bearish, flat | CFO and VP of Finance bought |

## Already ran up (most of the easy gain is gone)

CRVO +43%, NANO +27%, BORR +23%, COHR +14%, KDK +14%, ASTS +14%, ANAB +10%. The vs-insider figures are against the insider's purchase price.

RSI / MACD: none are overbought (all RSI under 70). BORR (62) and ANAB (61) are the most stretched; ANAB and BORR had bullish MACD crosses in the last 5 days, ASTS crossed today.

## Weaker signals

These buyers are funds or 10% owners, not executives, so the buys say less about the business:
- **Saba Capital** in MXF and DXYZ: it buys closed-end funds trading below the value of what they hold
- **Casdin** in LAB and **EcoR1** in ANAB: funds that already hold big stakes
- **SJT**: one 10% holder buying repeatedly

## RSI and MACD

Calculated from daily closes by `indicators.py` (also added to every `monitor.py` report). Check any ticker with `python3 indicators.py UPST GLXY`.

- **RSI(14)** runs 0 to 100. Under 30 is oversold (sold off hard, often near a bounce), over 70 is overbought.
- **MACD(12,26,9)** compares a fast and a slow moving average. "Bullish" means the MACD line is above its signal line; a **bullish cross** is the moment it moves above, often an early sign a downtrend is ending.
- **Best combo with insider buying:** executives bought, the stock is at or below their price, RSI is low (under ~40), and MACD has just crossed bullish. Right now that fits **LPG** and **TEAM** best. **PRE** and **DINO** are oversold but MACD hasn't turned yet.

## Jonathan's MarketPilot indicators

Ported from Jonathan's MarketPilot bots (`jjack26/Stocks`, `service/marketpilot/strategies/panel.py`) with the same formulas, checked against his pandas code. His bots run these on 1- and 5-minute bars; here they run on daily bars, so windows mean days. Run `python3 indicators.py --all UPST GLXY` for any ticker.

| Ticker | Trend (EMA20/50) | Bollinger %B | ATR % | z(20) | Ensemble | Setups firing |
|---|---|---|---|---|---|---|
| UPST | downtrend | 0.29 | 6.9% | −0.85 | 0/5 | - |
| GLXY | downtrend | 0.20 | 13.1% | −1.21 | 0/5 | - |
| LPG | downtrend | 0.36 | 4.2% | −0.54 | 1/5 | - |
| PRE | downtrend | 0.18 | 19.2% | −1.26 | 0/5 | - |
| TEAM | downtrend | 0.38 | 5.8% | −0.49 | 1/5 | - |
| DINO | downtrend | 0.20 | 4.3% | −1.19 | 0/5 | - |
| CRVO | mixed | 0.90 | 15.0% | +1.59 | 4/5 | Bollinger upper-band fade, ensemble bullish |
| BORR | mixed | 1.00 | 5.6% | +2.02 | 4/5 | OBV at 20-day high above VWAP, ensemble bullish |
| ANAB | mixed | 1.04 | 4.1% | +2.15 | 4/5 | ensemble bullish |

What they mean:
- **Trend:** close vs the 20- and 50-day EMAs. All five top insider setups are still in downtrends, so the insider buys are early, not confirmed by price yet.
- **Bollinger %B:** where the close sits in the 20-day Bollinger Bands (0 = lower band, 1 = upper band). Under 0.2 is stretched low; over 1 is above the upper band.
- **ATR %:** average daily range as % of price. GLXY and PRE swing 13-19% a day, so size positions small.
- **z(20):** how many standard deviations the close is from its 20-day average. BORR and ANAB are above +2, stretched high.
- **Ensemble (bot 93):** five votes: above 20-day VWAP, EMA9 > EMA20, MACD histogram > 0, RSI 50-70, relative volume ≥ 1.2. 4-5 is a buy signal in his system.
- **Setups:** his bot entries adapted to daily bars: RSI oversold bounce (21), RSI overbought fade (22), Bollinger lower bounce (24) and upper fade (25), Bollinger squeeze (12), 20-day Donchian breakout (13), z-score reversion (27), ATR compression breakout (16), NR7 breakout (47), OBV high above VWAP (49).
- Nov 27 was a half-day after Thanksgiving, so relative volume reads low for every ticker.

## How to read the signals

- **Strongest:** the CEO or CFO buying on the open market with their own money, especially after a drop, and without a pre-scheduled 10b5-1 trading plan.
- **Cluster:** several insiders buying in the same month.
- **Best entry:** the stock is still at or below the insider's price.
- **Ignore:** stock grants, option exercises, and shares sold to cover taxes.

These come from public filings. They are not guarantees, and insiders can be wrong.
