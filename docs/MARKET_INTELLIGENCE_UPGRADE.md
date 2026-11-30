# Zeks Casino — Market Intelligence Upgrade and Claude Handoff

**Target repository:** https://github.com/owenbates0214-cell/Zeks-Casino
**Research conversation date:** November 30, 2026

Claude: Read this entire file, inspect the target repository, and integrate these requirements into its existing architecture. The original discussion referred to MarketPilot and its approximately 100 agents; do not assume Zeks Casino has the same architecture. Verify what exists first. Preserve working features, credentials, and existing instructions. Add this document to `docs/MARKET_INTELLIGENCE_UPGRADE.md` and reference it from existing `CLAUDE.md` without overwriting unrelated instructions. Commit tested changes. Keep live trading disabled unless explicitly authorized. This is a consolidated handoff, not a verbatim transcript.

## 1. Mission
Build a private, continuously operating market intelligence system that detects publicly observable early catalysts and unusual capital flows before major price moves where possible. Do not merely report stocks after they rise 30%. Explain why capital may be moving, investigate competing explanations, and quantify evidence quality. Never guarantee returns or imply access to private trades or unreleased government decisions.

## 2. Repository audit
Inspect architecture, agent instructions, memory, data ingestion, dashboard, notifications, databases, backtests and paper trading. Identify missing, broken or redundant capabilities. Integrate incrementally rather than rebuilding. The original MarketPilot project used differentiated agents, supervisors and paper trading; adapt these concepts to Zeks Casino only where appropriate.

## 3. PWCM case study
On November 30 the user observed PWCM rising from roughly $0.35 to $0.48 (+36.6%). The conversation identified the following **unverified historical research leads**, not established facts: 2.54 million shares outstanding; market capitalization $890k–$960k before the rally; 130,240 shares short; average daily volume 112,480; prior Friday volume 214,500; 65.7 BTC worth about $5.1m as of October 31; 26 MW interconnected power infrastructure; secured debt declining from $19.4m to $1.25m; improved production and margins; $1m mining equipment expenditure; 600 additional miners; roughly 10% capacity increase; November 30 active hashrate target and additional deployment by mid-December; Nasdaq delisting determination and potential reverse split. Verify ticker, issuer, filings, corporate actions and every figure independently. The operational target is not a scheduled announcement. No confirmed new catalyst was established in the conversation. Possible explanations include anticipation, low liquidity, short covering, asset valuation reassessment and speculative momentum. None is proven. Investigate actual intraday volume, spread, news and filing timestamps. The lesson is to extract operational milestones before their dates and monitor abnormal activity before the rally, not to assume the milestone caused it.

## 4. SEC intelligence
Ingest 10-K, 10-Q, 8-K, 6-K, Forms 3/4/5, 13D/G and amendments, 13F, S-1/S-3, prospectus supplements, proxy, ATM, merger, listing compliance and restructuring disclosures. Extract buried operational deadlines, production increases, customer launches, contracts, construction and energization, debt maturities, financing, guidance, regulatory decisions, shareholder votes, splits, delisting hearings, warrants and dilution. Store ticker, CIK, accession, source URL, acceptance timestamp, exact excerpt and section, event date/range, confirmed/estimated/conditional status, impact, confidence and outcome. Never invent precision.

## 5. Predictive catalyst calendar
Track FDA and clinical milestones, earnings, product launches, mining expansion, data centers, semiconductor manufacturing, government contracts, regulatory hearings, index changes, debt, acquisitions, commercial deployments, infrastructure, macro releases, Fed decisions, tariffs and export restrictions. Monitor 30/14/7/3/1 days before, event day and afterward, adjusting intensity by reliability. Combine approaching catalysts with abnormal trading. Use PWCM as a historical test case.

## 6. Options intelligence
Monitor large call/put premiums, sweeps, blocks, short-dated OTM clusters, long-dated positioning, strike/expiry concentration, IV/skew, net premium, put/call ratios, bid/ask aggressiveness, multi-leg spreads and gamma conditions. Flag volume/OI ratios 5x, 10x, 20x, 50x, 100x, 500x but account for tiny denominators, absolute premium and liquidity. Record ticker, underlying price, strike, expiry, execution/publication timestamps, contracts, premium, OI, historical baseline, IV, delta, moneyness, bid/ask/midpoint, possible spreads/hedges, opening/closing uncertainty, next-day OI and catalyst. Aggregated chain volume is not one buyer; calls are not automatically bullish; gross premium is not net directional premium. Weekend reports generally describe earlier executions.

## 7. Historical options leads — independently verify
NVDA: $55.3m March 2027 $165 calls; $11.4m Nov 30 $150 calls. SNDK: $4.9m Dec 4 $90 calls. MU: $10.8m $640 calls and mixed $620/$640/$680 strikes. INTC: $136m Feb 2027 $40 calls with extraordinary reported volume/OI; $1.8m Dec 4 $57 calls. QCOM: $10.5m Dec 4 $170 calls, 17.6x OI. MCHP: 7.5x typical options volume. MRNA: $3.1m combined Dec 4 $225/$235 calls. ANT, UMC and GOOGL were also discussed. Scanner timestamps were questionable. Validate contract existence, split adjustments, execution date, premium, expiry and interpretation; quarantine invalid or stale records.

## 8. Corporate insider monitoring
Prioritize discretionary open-market purchases by executives, directors, founders and beneficial owners, especially independent clusters, meaningful increases in holdings and purchases near public catalysts. Distinguish compensation, exercises, gifts, withholding, reinvestment, automatic plans, private placements and indirect ownership. Compare to existing holdings, historical behavior, market cap, liquidity, financial condition and upcoming events. Purchases do not prove advance knowledge.

## 9. Historical ownership leads — independently verify
LAB/Casdin: 3.55m shares/$2.1m; BETA/Michael Robert Stone: 80k shares/$1.26m indirect; GNL/Michael Monahan: 10k/$64,990; IPWR/David Somo: 35k/$59,500; PDYN/Michael Young: 12k/$27,400; BOLT/Deep Track: 5.15% stake; CTSO: $485k across five insiders; PRE: $1.26m across three; BTDR/Tether: reported accumulation; COHR: indirect purchases; GLXY: $1m across insiders; USAR: $10.47m institutional holding potentially old; KEYS: $3.85m CEO sale under preexisting plan. Verify primary filings, actual transaction dates and publication dates. Deduplicate.

## 10. Political and government intelligence
Monitor legally public congressional and spouse STOCK Act disclosures, administration ethics disclosures, official statements, agency decisions, government contracts, subsidies, tariffs, export controls, AI, energy, defense, rare earth and FDA policies. Prioritize NVDA, AMD, INTC, MU, AVGO, semiconductor equipment, AI infrastructure, nuclear, defense, domestic manufacturing, biotech and digital assets. Distinguish documented transaction, delayed disclosure, public policy, plausible economic connection and speculation. Never allege illegal insider trading or leaked decisions without evidence. Record both transaction and disclosure dates.

## 11. Institutional positioning
Track hedge funds, activists, sovereign funds, specialized investors and beneficial owners. Identify new/increased/reduced/exited positions, threshold crossings, concentrated investments, strategic placements, activist campaigns and index-driven flows. Distinguish passive from discretionary ownership. Quarterly 13F positions are delayed snapshots, not proof of current buying.

## 12. Bitcoin and MSTR
Monitor BTC spot/futures, funding, OI, liquidations, ETF flows, exchange flows, public blockchain transfers, holder behavior, realized price, liquidity, stablecoins, dollar, yields, Fed expectations and momentum. For MSTR track BTC holdings/cost, equity/preferred issuance, convertible debt, dilution, financing, premium to BTC-related NAV, index changes, short interest and options. Historical conversation leads requiring independent verification: November 30 $71.5m BTC purchase, 852,500 BTC holdings and alleged MSCI removal at market close. Test whether verified index rebalancing produces statistically useful entry opportunities. Never assume forced selling or rebound is guaranteed. Watch BTC stabilization and MSTR relative strength rather than relying on PWCM's move.

## 13. Sympathy and relationship graph
Investigate MSTR, IREN, HIVE, BTDR, CIFR, CLSK, MARA, CAN, BTBT and BITF as historical related-stock leads; verify current names/tickers and listings. Distinguish BTC treasury exposure, mining economics, hardware demand, AI hosting and power infrastructure. Map suppliers, customers, competitors, partners, shared investors, commodity/policy exposure and historical correlations. A company-specific catalyst need not move peers. Canaan is not Bitmain; verify actual supplier relationships.

## 14. Microcap risk and valuation
Track market cap, enterprise value, float, fully diluted shares, warrants, convertibles, ATM, cash burn, debt, restricted assets, margins, going concern, listing status, reverse splits, borrow, short interest, spreads, halts and promotion. Gross assets exceeding market cap do not establish undervaluation; account for liabilities, preferred claims, financing, dilution and liquidation costs. Flag manipulation risk and avoid chasing illiquid rallies blindly.

## 15. Real-time abnormal trading
Scan time-of-day-adjusted relative share and dollar volume, premarket/after-hours moves, spread, acceleration, trade frequency, VWAP, opening ranges, liquidity, halts and blocks. Distinguish execution versus reporting time, corrections, off-exchange prints, aggregation, auctions and index rebalancing. Compare first 30 minutes with historical first 30 minutes, not whole-day averages. Explicitly disclose feed coverage and delays.

## 16. Sudden-move investigation
When a stock moves sharply, automatically check company releases, filings, scheduled milestones, contracts, ownership, insider purchases, volume, sector, BTC, short covering, listing status, splits, promotions, liquidity, credible news, related-company news and corporate actions. Rank explanations with evidence for and against. Unknown is a valid answer.

## 17. Early-warning fusion
Combine independent catalyst, volume, ownership, options, fundamentals, policy, technical, sector and macro evidence. Bearish signals include dilution, delisting, liquidity, regulatory failures, debt, exits and weak fundamentals. Do not double count correlated price-derived indicators. Alert before a move when evidence supports it, not merely after headlines.

## 18. Scoring
Initial research weights: catalyst 20%, abnormal trading 15%, institutions 15%, insiders 10%, fundamentals 10%, technicals 10%, sector/macro 10%, reliability 10%. Calibrate out of sample. Separate direction, opportunity, risk, timing, evidence quality and reward/risk. Penalize stale/unverified data, dilution, delisting, insolvency, spreads, promotion, overextension and contradictions. High upside cannot override poor evidence.

## 19. Agent specialization
If the repository supports agents, differentiate SEC, catalysts, political, insider, institutional, activist, options, extended-hours, microcap, dilution, distress, biotech/FDA, semiconductors, AI/data centers, power, nuclear, defense, rare earth, BTC/miners/MSTR, macro/Fed, momentum, mean reversion, shorting, breakout, regime, statistical arbitrage, event-driven, sentiment, verification, relationship mapping, risk and audit roles. Avoid herd behavior. Cash/no trade is valid.

## 20. Adversarial supervisors
Require independent bull, bear, catalyst, market activity and verification reviews for high-impact signals. Supervisors reconcile evidence and decide alert, research, paper trade or reject. Record disagreements. PWCM example: asset valuation versus liabilities/dilution/listing risk; verify milestone and volume separately.

## 21. Memory and learning
Maintain timestamped research journals with hypotheses, evidence, contradictions, catalysts, outcomes, entries/exits, false alerts, missed moves, data errors and regimes. Review PWCM after the event: when was the milestone public, when did abnormal volume appear, what happened afterward, could an earlier alert have been justified? Never retroactively use unavailable information.

## 22. Backtesting
Use reliable point-in-time data across bull/bear, volatility, rate, tech, crypto, earnings, regulatory and small-cap regimes. Prevent look-ahead, survivorship, leakage, overfitting and incorrect corporate actions. Include delisted stocks, spreads, slippage, fees, borrow, latency, liquidity, market impact and halts. Measure return, risk-adjusted return, drawdown, profit factor, win rate, expectancy, false positives, precision, lead time, after-cost performance and SPY/QQQ benchmarks. Walk-forward and out-of-sample validation required.

## 23. Missed opportunities
Daily review stocks moving 10/20/30/50/100%+. Determine whether detected before move and why missed: filings, milestones, options, insiders, political/institutional data, contracts, relationships, premarket or genuinely unpredictable. Do not invent hindsight explanations.

## 24. Sources and cost
Prioritize SEC EDGAR, investor relations, Nasdaq/NYSE, House/Senate disclosures, OGE, FDA, ClinicalTrials.gov, Federal Register, White House, Commerce, Energy, Defense, USAspending, SAM.gov, FRED, BLS, BEA, Fed, CFTC, FINRA, official options exchanges, Alpaca, public blockchain, ETF issuers and credible news. Evaluate cost, limits, delay, history, coverage, licensing, API and permitted automation. Respect access controls and rate limits. Prefer low-cost deterministic processing and reserve expensive models for complex research.

## 25. Data integrity
Store source URL/type, retrieval/publication/execution timestamps, raw record where permitted, parsed record, corporate actions, delay and limitations. Classify verified primary, corroborated secondary, single secondary, unverified, conflicting, stale or invalid. Quarantine expired-before-execution options and inconsistent records. Never promote unverified leads silently. Reconcile conflicting data.

## 26. Notifications
Use existing notification infrastructure (Telegram if supported). Send only material NEW well-supported anomalies, even before price movement when warranted. Include ticker, direction, quote/time, event, significance, execution/publication time, instrument/strike/expiry, shares/premium/range, baseline, alternative explanations, catalyst, bull/bear case, risks, invalidation, early versus post-news, source links and limitations. Deduplicate with fingerprints, cooldowns and material-change detection. No routine noise or no-event notifications. Reporting delays explicit.

## 27. Dashboard
Integrate developing opportunities, catalyst calendar, options, insiders, politics, institutions, BTC/MSTR, AI/semis, microcaps, contracts, abnormal activity, agent research, supervisor debates, risks, missed opportunities and alert performance. Leaderboard: ticker, quote/time, change, relative volume, market cap, opportunity/risk/reliability scores, bias, next catalyst, independent supporting/contradicting signals and update time. Click through to evidence. No fabricated placeholder data; maintain performance.

## 28. Continuous operation
Operate 24/7 where infrastructure permits, respecting exchange calendars. Market hours: live data. Overnight/weekends: filings, disclosures, announcements, global markets, BTC, catalyst research, backtests, learning and integrity checks. Use event triggers, caching, budgets, rate limits, retries and recovery. Do not claim background work is running without actual deployment and health checks.

## 29. Paper trading
Integrate validated signals into paper trading only. Test anticipation, post-news momentum, insider/institutional, options-derived equity, BTC, sympathy, microcap, short, mean reversion, index and earnings strategies. Respect capital allocations and aggregate sector/factor exposure. Track independent agent results. No real-money orders without explicit authorization.

## 30. Immediate research backlog
Verify PWCM's actual rally cause, November 30 milestone, later announcements, abnormal volume before the move, ownership, BTC assets, liabilities, dilution, Nasdaq status and peer relationships. Verify all historical options and insider leads above. Verify MSTR purchase and alleged index removal from primary sources and test any actual rebalancing effect. Find current overlooked public catalysts with multiple independent signals. Determine earliest available source and architecture gaps. Use actual current date, not historical conversation date, for live research.

## 31. Implementation phases
1. Audit target repository. 2. Data integrity and timestamps. 3. SEC extraction and catalyst calendar. 4. Options/ownership/political/abnormal flow. 5. Fusion and adversarial review. 6. Dashboard and alerts. 7. Backtesting. 8. Missed-opportunity reviews and continuous learning.

## 32. Working instructions
Do not stop at a theoretical plan. Inspect code and implement incrementally where permitted. Run tests, verify regressions, document decisions, update memory and commit changes. Report blockers (API keys, paid feeds, permissions, infrastructure) without pretending they are resolved. Continue independent work where possible. Preserve progress across context limits. Do not bypass usage restrictions. Do not expose credentials or publish private strategy material outside the authorized repository.

## 33. Success criteria
Detect PWCM-like setups before major moves when legitimately observable evidence exists, while refusing to invent certainty when the cause is unknown. Measure alert precision, lead time and after-cost paper performance. The objective is timely, reliable research, not maximum alerts or guaranteed profits.

## Claude's first action
Confirm the repository is Zeks-Casino, add this handoff as a persistent project document, preserve existing CLAUDE.md and append a reference, then audit and begin the highest-impact missing implementation. Report exact changed paths, commits, tests, limitations and next steps. ChatGPT could not access this repository from its connected GitHub account, so no repository changes were made before this handoff.
