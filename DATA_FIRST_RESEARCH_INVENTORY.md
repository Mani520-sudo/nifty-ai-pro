# NIFTY AI PRO — data-first research inventory (2026-12-08)

Objective: maximize independently validated net predictive and trading value; no routine premium reviews. Do not conflate availability, coding, generated tests, market training, out-of-sample evidence or live readiness. All real-data access remains subject to actual rights and local data admission; existing disabled release and warehouse unchanged. Budget target zero, overall ceiling INR 2000 requires explicit purchase approval.

| Family | Current evidence | Next research |
|---|---|---|
| Native index OHLC | Historical collection previously indexed; quality and rights not admitted | Audit gaps, timestamps, duplicates, OHLC, session calendar, revised records, compare 1m/5m |
| Candle geometry and patterns | 76-feature standalone generated prototype includes 18 flag candidates; prior repository geometry module exists | Test all relevant definitions, trend-conditioned hammer/hanging man/shooting star, tweezers, gaps, sequences and rarity; no assumed efficacy |
| Trend/momentum | EMA, SMA, MACD, Wilder RSI, returns in generated prototype; prior modules exist | ROC, ADX/DMI, stochastic, CCI, oscillators, slope, divergence with confirmation |
| Volatility | ATR, Bollinger, realized vol in generated prototype | Keltner/Donchian, Supertrend, volatility regimes, shocks, range estimators |
| Support/resistance and price action | Lagged ranges, breakout, Fibonacci prior-range proxies, efficiency | Opening range, prior day/week levels, gaps, pivots, false breakout, swing structure with causal confirmation |
| Chart patterns | Pending | Double tops/bottoms, triangles, channels, flags, head-and-shoulders; objective causal definitions |
| SMC/ICT | Pending | Structure break, change of character, liquidity sweep, fair value gap, order-block proxies; test as hypotheses, not observed institutional orders |
| Multiframe | Completed 5/15/30m body/range prototypes; existing registered-close module | 1m to daily/week features, complete bars, prior sessions, no partial future information |
| Volume/VWAP/market profile | Index volume not established as traded volume | Admitted futures/constituent traded volume, relative volume, VWAP, volume profile, OBV; avoid synthetic index volume |
| Options and futures | Actual expired intraday contracts and quote history not acquired in this increment | Contract-specific OHLC/OI, expiry/strike selection, term structure, IV/skew/Greeks, PCR, futures basis, roll and costs; point-in-time chain snapshots; no inferred missing quotes |
| Constituents/sectors/breadth | Pending | Historical membership and weights, stock splits/corporate actions as known then; breadth, sector returns, dispersion, contributions |
| Cross-market | Pending | India VIX, GIFT NIFTY, Asian/US markets, rates, USD/INR, crude, gold; exchange clocks, lag and holidays |
| Macro/news | Pending | RBI, CPI, policy and scheduled surprises, company events, time-stamped news and revisions; original availability and terms |
| Microstructure | Pending | Bid/ask, spread, depth, quote/trade imbalance, liquidity, execution; historical coverage not verified |
| Calendar/flows | Pending | Time of day, weekday, expiry, holidays, FII/DII and participant data only after release |
| Models | Logistic, LightGBM, XGBoost, CatBoost synthetic fits; frequency baseline | Persistence, statistical models, RF, linear/logistic, gradient trees, TCN, GRU/LSTM, transformers, calibrated ensembles only if evidence supports |
| Evaluation | Synthetic chronological folds, prefix/gap checks | Nested chronological splits, common sample coverage, ablation, multiple testing, day-block uncertainty, calibration and untouched holdout; horizons 1/3/5/10/15/30m, 09:15–10:30 IST; separate option execution backtest |
| Trading outcomes | No market evidence | Actual option quotes/trades, spreads, fees/taxes, slippage, non-execution, risk and abstention; paper-only until validated |

Sources checked 2026-12-08 (documentation, not authenticated retrieval or usage permission):
- https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/ — native historical candles; assess entitlement, interval/date coverage and terms.
- https://upstox.com/developer/api-documentation/announcements/expired-instruments-api/ and https://upstox.com/developer/api-documentation/rate-limiting/ — expired contract history is Upstox Plus; do not assume free access or purchase.
- https://www.nseindia.in/static/resources/historical-reports-capital-market-daily-monthly-archives and https://www.nse.in/all-reports-derivatives — public report listings, India VIX, contract-wise and daily archives; daily reports are not intraday chain snapshots. Verify each file and applicable rights.
- https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html and https://fred.stlouisfed.org/docs/api/fred/release/dates.html — vintage/release dates, not necessarily actual intraday data availability. Assess series rights individually.
- News, historical membership, tick data, global intraday sources still need verification. No data fetched and no paid subscription purchased this turn.

Standalone local generated prototype: nifty_feature_expansion.py SHA256 82f6a430a9944efac7896710845fa08e9d394b7a6afdf9c7ea051250cbbf3c1a, results JSON SHA256 c4eccb8a433e861cd8e8a3fac7de615969887823e4eb58f6eb3066ee3368059f. Executed 703 generated sessions, 52725 candles, 76 columns, 75 prefix comparisons (two generated sessions), gap checks, six horizon label checks, 12 model fits at 5m only, 16.05 sec. Synthetic pattern thresholds are preliminary, not canonical/validated; no market accuracy claims. Source and results delivered as chat artifacts, not committed to repository in this change. Existing repository feature modules not replaced. Actual market training remains pending; no new data collection, spending, deployment or approval state changes.

Next: integrate and test the expanded features with the existing registered calendar and admitted local data; implement remaining candle-only families; investigate historical options and constituent coverage in parallel. Do not add new internal review cycles for ordinary experiments.


## Increment 2 — generated price-action and indicator research (2026-12-08)

Standalone expanded prototype executed in ChatGPT container, no actual data read. 128 total columns (52 additional), 703 generated sessions / 52,725 bars, 75 prefix comparisons on two sessions, missing-bar checks and handcrafted causal pivot/fair-value-gap checks passed. 27 model fits: 4 models across 3 chronological folds at 5 minutes, logistic across 3 folds at each of 1, 3, 10, 15, 30 minutes. Combined completed fit batches 56.704 seconds; monolithic command hit environment timeout; results saved from successful separate batches. Synthetic results are not market evidence.

New implementations: Wilder DMI/ADX, stochastic K/D, Williams %R, CCI, Keltner, Supertrend, opening ranges at 5/15/30 minutes, prior-range liquidity sweep and structure break candidates, three-bar FVG, causal two-bar-delayed swing confirmation, swing-break/change-of-character proxies, double top/bottom candidates, higher high/lower low and contracting swing-range proxies. Pattern thresholds are preliminary hypotheses. These are OHLC descriptors, not observed institutional orders. Still pending: other named patterns, full chart formations and order-block definitions, cross-session features, volume, VWAP, options/futures, news/global context, historical constituent data, microstructure, real-data ablation and validation. 128 columns is not a completeness or quality claim.

Artifact SHA256:
- nifty_price_action_research.py e5ca2d4812e3a483235e00aab8b79b1b7d0d78827f77824c12041459d55c0fc8
- nifty_price_action_results.json 6cf86c5f81c919e42d84c84009c758b9357f1352d64a8f15c65fbdf6e7a9a9ef

Artifact source and results available as chat files, not committed here; only this inventory is updated. No costs, new source collection, authorization, installation or market data fitting. Next priority is actual data admission plus registered-calendar adapter and completing data coverage; routine synthetic coding does not require premium review.


## Increment 3 — calendar-aligned generated research (2026-12-08)

Executed standalone nifty_dated_research.py with the prior 128-feature modules in ChatGPT container. Transcribed the 2022–2024 morning calendar subset from warehouse_plan.py blob 3b8647e36ac4bf0eae234dc7906e92a0272a9eb1 and the three outer date folds from RETROSPECTIVE_DIRECTION_STUDY_DRAFT.json. This is not an original archive adapter or independent calendar verification. Registered aggregate counts and all three outer train/test five-minute denominators plus calibration denominator matched the draft. 743 full calendar sessions, 703 retained after January 2022 and April 2024 exclusions, 700 mornings, 3 evening-only, 2 shortened 45-minute mornings, 52,440 generated morning bars. Previous rectangular 52,725 fixture count was not the correct scheduled morning denominator. All six horizon label masks and gap checks passed; four shortened-session prefix checks passed. 12 fits (4 model families x 3 outer folds) at 5 minutes, 29.132 seconds. Calibration reserved, not fitted; no validation/holdout market use. Six scheduled endpoint totals: 1m 51740, 3m 50340, 5m 48940, 10m 45440, 15m 41940, 30m 31440. Generated coverage 100% does not establish actual coverage. Models fixed, no market performance claim. No new feature family or actual-data reader implemented this increment.

Artifacts (chat files, not committed): nifty_dated_research.py SHA256 9aecbaf48d3aa1b16529933133233a2119807d789aca67b600c04c4799bb281f; nifty_dated_research_results.json SHA256 e6136e6c856bbd0dfe5f27577569070e34a7d9509ec272df15b435f8b0e33ac5. Dependencies are the earlier three standalone generated-only modules. No real-data access, new acquisition, spending, deployment or governance changes. Actual account rights not established; actual quality unknown. Prioritize resolving those and integration over further repeated synthetic fitting.


## Increment 4 — provider policy and in-memory adapter (2026-12-08)

Current official Upstox API usage policy https://upstox.com/developer/api-documentation/api-usage-policy/ explicitly permits private local long-term retention, private ML/backtesting and private paper trading; prohibits redistribution or sharing market data with other users. This resolves the general published policy question, not actual account-specific rights, source authentication or any existing authorization pin. No actual access or account attestation inferred. Historical candle documentation https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/ also lists India VIX and global indices and indicators including USD INR and oil; historical coverage for each series still to be verified. Expired contracts remain Plus-only per https://upstox.com/developer/api-documentation/rate-limiting/. No new request or purchase.

Created local downloadable nifty_training_bundle.zip (SHA256 85fb27d4bba24064efb0771480fdae377744f7454cf1eeeaa55707dc54a8eb15) with four previously executed generated research modules, dependency version inventory, README, pure in-memory morning_adapter.py and six adapter tests. Adapter accepts already-admitted aware minute-close times and positive coherent Decimal OHLC only; rejects scope violations, duplicates, invalid timestamps and unsupported float representations; maps into fixed 703-session/52440-slot morning calendar with missing slots left NaN. Six tests executed successfully (0.073 sec), including empty/sparse fixtures and shortened sessions. No file or network reader, real data fitting, authorization promotion or warehouse modifications. Bundle is a chat artifact, not committed executable code. Dependency versions reflect ChatGPT environment, not verified Mint lock. No repeat synthetic training or premium review this increment. Next: confirm account ownership and any applicable additional restrictions, then complete local admitted access and quality checks; no need to repeat general provider policy research.
