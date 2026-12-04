# CURRENT TASK - Complete Data Acquisition

PRIORITY: HIGH

Read all existing source code, architecture,
tests and previous project findings.

Do not begin model training or Phase 3 development.

Research and implement acquisition support for
all materially relevant observable market drivers.

REQUIRED DATA GROUPS:

1. India VIX historical data.
2. Historical NIFTY constituent membership.
3. Constituent-stock historical OHLCV.
4. Fixed-contract historical CE/PE candles.
5. Expired options.
6. Historical futures.
7. Open interest and volume.
8. Implied volatility and Greeks.
9. Historical bid/ask quotes.
10. Market depth and liquidity.
11. FII/DII activity.
12. Global market indices and futures.
13. Crude oil.
14. Gold.
15. USD/INR and relevant currencies.
16. RBI announcements and interest rates.
17. Inflation, GDP and macroeconomic indicators.
18. Historical financial news.
19. Live financial news.
20. Corporate announcements.
21. Earnings and economic calendars.
22. Expiry, settlement and contract masters.
23. Corporate actions and index rebalancing.
24. Trading sessions and exceptional market events.

Investigate existing Upstox and Groww access first.

Find free public alternatives with documented
usage rights for missing datasets.

No new demat accounts or paid subscriptions.

SOURCE RESEARCH REQUIREMENTS:

For each candidate provider record:

- Official documentation URL.
- Exact API endpoint and parameters.
- Authentication requirements.
- Existing account entitlement.
- Historical date coverage.
- Data granularity and available fields.
- Timestamp semantics.
- Rate limits and pagination.
- Storage and retention permissions.
- Personal research and ML-use rights.
- Redistribution and cloud restrictions.
- Costs and subscription requirements.
- Known limitations.
- Point-in-time availability and leakage risks.
- Alternative sources.

Do not assume publicly accessible means licensed.

IMPLEMENTATION REQUIREMENTS:

- Reuse existing warehouse infrastructure.
- Independent provider adapters.
- Resumable acquisition.
- Durable checkpoints.
- Bounded retries and request budgets.
- Rate-limit handling.
- Deduplication.
- Checksums and immutable provenance.
- Data normalization.
- Calendar awareness.
- Point-in-time timestamps.
- Explicit missing-data handling.
- Quarantine questionable records.
- Separate sealed holdout storage.
- No fabricated replacement data.
- No unauthorized scraping.
- No actual authenticated broker requests
  from the development laptop.

Historical options candles are not substitutes
for executable bid/ask quotes.

DELIVERABLES:

1. DATA_SOURCES.md
2. ACQUISITION_PLAN.md
3. Provider acquisition adapters.
4. Synthetic regression tests.
5. One-command acquisition runner.
6. ACQUISITION_READINESS_REPORT.md
7. Updated PROJECT_STATUS.md

The final runner must execute on the personal
laptop after genuine acquisition and rights review.

Report every source as:

PASS / FAIL / BLOCKED / NOT RUN

Unknown coverage, permissions or entitlement
must remain BLOCKED.

Do not invent approval records.
Do not claim profitability.
Do not modify frozen architecture without review.
