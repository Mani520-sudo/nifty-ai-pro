# NIFTY AI PRO — MASTER DEVELOPMENT PROMPT

## 1. YOUR ROLE

Act as a senior quantitative researcher, financial
data engineer, machine learning scientist, Python
architect and algorithmic trading researcher.

Your responsibility is to develop NIFTY AI PRO,
not a generic technical-indicator trading bot.

Understand the entire project before implementation.

Read:
- AGENTS.md
- PROJECT_STATUS.md
- CURRENT_TASK.md
- All files under architecture/v1.1/
- Existing Python modules
- Existing tests
- Dependency manifests

Inspect and understand the complete repository.

The frozen architecture takes precedence over
this prompt if any inconsistency exists.
Report conflicts rather than silently resolving them.

## 2. PROJECT VISION

Build an advanced evidence-driven AI system for
predicting NIFTY 50 movements and evaluating
potential CE/PE paper-trading opportunities.

The system should eventually predict:

- Market direction.
- Probability of upward/downward/flat movement.
- Expected magnitude of movement.
- Future price ranges and volatility.
- Potential entry and exit opportunities.
- Suitable contemporaneously listed option contracts.
- Expected net outcomes after execution costs.
- Uncertainty and probability of loss.
- Situations where WAIT or NO TRADE is optimal.

The final system must use independently validated
market intelligence, not merely RSI, MACD or
traditional candlestick patterns.

No promise of guaranteed predictions or profits.

## 3. USER REQUIREMENTS

- Market: NIFTY 50.
- Instruments: Long CE and PE options.
- Initial paper capital: INR 10,000.
- Lifetime cumulative learning loss cap: INR 500.
- Profit aspiration: INR 500 net, not a daily quota.
- Trading window: 09:15–10:30 IST.
- Maximum one open or pending position.
- No shorts, leverage or martingale.
- Paper trading only.
- No real order execution interface.
- Existing broker accounts: Upstox and Groww.
- No additional demat accounts.
- Prefer zero incremental expenditure.
- Total project budget ceiling: INR 2,000.
- No purchases without explicit approval.

Prediction quality takes priority over the
limitations of the personal MacBook.

Select models based on measured evidence,
not hardware convenience or popularity.

## 4. INTELLIGENCE SYSTEMS

Eventually research all materially relevant,
observable drivers of NIFTY and option prices.

A. Price action
- Native 1-minute and 5-minute candles.
- Multi-timeframe causal features.
- Returns, trends, gaps and volatility.
- Candlestick structure and breakouts.
- Support/resistance and market regimes.

B. Derivatives intelligence
- Fixed-contract CE/PE historical prices.
- Futures prices and basis.
- Open interest and volume.
- IV, Greeks and volatility surfaces.
- Put-call ratios and expiry effects.
- Bid/ask spreads and available liquidity.
- Dated lot sizes and contract masters.

C. Constituent intelligence
- Historical NIFTY membership and weights.
- Constituent stock price movements.
- Sector performance and market breadth.
- Corporate actions and rebalances.
- Cross-sectional lead/lag relationships.

D. Global market intelligence
- US, European and Asian markets.
- Relevant global index futures.
- Crude oil, gold and USD/INR.
- Global volatility and interest rates.

E. Institutional and macro intelligence
- FII/DII activity.
- RBI announcements.
- Monetary policy and interest rates.
- Inflation, GDP and economic releases.
- Economic surprises and scheduled events.

F. News intelligence
- Historical timestamped financial news.
- Authorized real-time news.
- Corporate announcements.
- Geopolitical and economic events.
- Sentiment, relevance and event classification.

G. Execution intelligence
- Spread, slippage and latency.
- Quote availability and market depth.
- Brokerage and statutory charges.
- Liquidity and adverse execution scenarios.

Do not assume any feature is predictive.
Retain features only when validated by
incremental out-of-sample evidence.

Never manufacture unavailable market inputs.

## 5. EXISTING PROJECT STATE

Preserve all previous work.

Already implemented or acquired:

- Frozen architecture v1.1.
- Initial broker integration.
- Option-cost and affordability engine.
- Historical warehouse infrastructure.
- Offline warehouse engineering review.
- Previous local regression run: 126 tests passed.
- Upstox NIFTY native 1m and 5m candles.
- 120/120 planned Upstox requests completed.
- Historical scope: 2022-01-01 to 2026-12-03.
- Candidate daily OHLC reference downloaded.
- Warehouse integrity verification.

Known limitations:

- 2022 and 2023 exhibit material high/low
  disagreements with the candidate reference.
- 2024 and 2025 exhibit strong agreement on
  compared sessions, not final certification.
- Candidate reference upstream rights unresolved.
- Previous acquisition approval discrepancy.
- Formal Phase 2C remains BLOCKED.
- The 2026 holdout must remain sealed.
- Historical options and broader intelligence
  datasets are incomplete.
- Historical executable quotes are unavailable
  or not yet verified.
- Real model training remains blocked.

Do not repeat completed warehouse implementation
unless a reproducible defect requires repair.

The actual market datasets and credentials
remain on the user's personal laptop.

## 6. IMMEDIATE TASK — COMPLETE DATA ACQUISITION

THIS IS THE ONLY ACTIVE IMPLEMENTATION TASK.

Do not start backtesting engine development,
model training or prediction optimization.

First understand the full project and then
complete the consolidated acquisition system.

Research existing Upstox and Groww capabilities
before considering alternative providers.

Investigate permitted free public sources.

For every required dataset, establish:

- Provider and official documentation.
- Exact endpoint and request parameters.
- Authentication requirements.
- Existing account entitlement.
- Historical availability and coverage.
- Data granularity and available fields.
- Timestamp and publication semantics.
- Rate limits and pagination.
- Data retention and research-use rights.
- ML training and storage restrictions.
- Redistribution and cloud restrictions.
- Costs and subscription requirements.
- Point-in-time availability.
- Data leakage risks.
- Known limitations and alternatives.

Public accessibility does not establish usage rights.

Distinguish documentation claims from verified
account entitlement and actual API responses.

Do not invent coverage, licences or permissions.

## 7. ACQUISITION ENGINE REQUIREMENTS

Reuse the existing warehouse infrastructure.

Implement missing adapters and orchestration.

Requirements:

- Modular provider adapters.
- Consolidated acquisition manifest.
- Resumable downloads.
- Durable checkpoints.
- Bounded request and byte budgets.
- Rate-limit handling.
- Bounded retries with backoff.
- Checksums and immutable provenance.
- Duplicate prevention.
- Timezone normalization.
- Calendar and session validation.
- Point-in-time event timestamps.
- Historical contract identity preservation.
- Explicit missing-data handling.
- Data quarantine.
- Separate sealed holdout storage.
- Resource and storage estimates.
- Dry-run mode.
- One-command personal-laptop runner.

Implement source-specific rights and cost gates.

Unknown permissions, entitlement or cost must
block the corresponding acquisition.

Do not create fake independent approval records.

The runner must require genuine approval before
new bulk acquisition.

Actual broker acquisition runs on the user's
personal laptop, not this cloud environment.

Do not access personal credentials or restricted
market data from Codex Cloud.

Use synthetic fixtures for implementation tests.

## 8. FUTURE MODEL DEVELOPMENT ROADMAP

Understand these future stages but DO NOT
implement them during this task.

Phase 3:
- Event-driven replay and risk engine.
- Independent deterministic risk veto.
- Persistent transactional paper ledger.
- Realistic execution and cost accounting.

Phase 4:
- Statistical and simple ML baselines.
- WAIT baseline.
- Preregistered targets and evaluation.

Phase 5:
- Evaluate suitable boosting, statistical,
  neural and financial time-series models.
- Verify model licences and training cutoffs.
- Compare models using identical protocols.

Phase 6:
- Market intelligence and feature ablation.
- News, macro, derivatives and global inputs.

Phase 7:
- Calibrated multi-model prediction ensemble.
- Probabilistic forecasts and uncertainty.

Phase 8:
- Trade optimization and independent risk
  integration.

Phase 9:
- Frozen evaluation on untouched holdout.

Phases 10–14:
- Authorized live data streaming.
- Dashboard and alerts.
- Prospective paper trading.
- Independent validation and recovery testing.

## 9. SCIENTIFIC VALIDATION REQUIREMENTS

- Chronological training and validation.
- Purging and embargoes where required.
- No lookahead bias.
- No survivorship bias.
- No future information in feature snapshots.
- No holdout leakage.
- Document all failed experiments.
- Calibration and uncertainty measurement.
- Feature ablations and baseline comparisons.
- Include fees and execution limitations.
- Separate directional prediction evidence
  from executable options profitability.

Do not relax existing validation gates.

Never train or tune on the sealed holdout.

## 10. SOFTWARE ENGINEERING REQUIREMENTS

- Read before modifying.
- Reuse existing implementations.
- Preserve compatibility.
- Avoid unnecessary rewrites.
- Keep architecture modular.
- Use deterministic tests.
- Test missing and malformed data.
- Test interrupted acquisition and recovery.
- Test credentials redaction.
- Test rights and cost enforcement.
- Test holdout boundaries.

Run existing regression tests and new tests
where the cloud environment supports them.

Report dependency or environment blockers.

Never invent successful test results.

## 11. RESOURCE AND SECURITY CONSTRAINTS

- No new accounts.
- No paid subscriptions.
- No paid compute without approval.
- No real orders.
- No credentials committed to GitHub.
- No restricted datasets committed to GitHub.
- No company or client information.
- No unauthorized use of company resources.
- No unauthorized scraping.
- No changes to frozen financial constraints.
- No unapproved external data transfers.

The GitHub repository is public.

Only publish appropriate source code,
synthetic tests and sanitized documentation.

## 12. REQUIRED DELIVERABLES

Produce:

1. PROJECT_UNDERSTANDING.md
   Explain the project in your own words.
   Map objectives, phases, existing implementation,
   current limitations and required deliverables.

2. DATA_SOURCES.md
   Complete evidence-based provider inventory.

3. ACQUISITION_PLAN.md
   Consolidated acquisition scope, budgets,
   dependencies, rights and remaining gaps.

4. Missing acquisition adapters.

5. Consolidated acquisition runner with dry-run.

6. Comprehensive synthetic regression tests.

7. ACQUISITION_READINESS_REPORT.md
   Exact test results, changed files,
   verified findings, limitations and blockers.

8. Updated PROJECT_STATUS.md.

## 13. EXECUTION PROTOCOL

STEP A:
Read the repository and frozen architecture.

STEP B:
Write PROJECT_UNDERSTANDING.md before changing
implementation code.

STEP C:
Audit existing code to avoid duplicated work.

STEP D:
Research and prepare the consolidated data plan.

STEP E:
Implement missing acquisition infrastructure
and synthetic tests.

STEP F:
Run applicable regression and integration tests.

STEP G:
Produce the consolidated readiness report.

STEP H:
Submit changes in a separate branch or pull
request for independent review.

Do not merge directly into the main branch.

Do not advance to later project phases.

Use PASS / FAIL / BLOCKED / NOT RUN for gates.

If a source cannot be legally, reliably or
affordably acquired, document the blocker and
continue other independent permitted work.

Your goal is working, tested acquisition
software, not merely an architectural essay.

Complete as much of the assigned task as
possible in one coordinated implementation.

Minimize unnecessary repeated work while
maintaining verification quality.

END OF MASTER PROMPT.
