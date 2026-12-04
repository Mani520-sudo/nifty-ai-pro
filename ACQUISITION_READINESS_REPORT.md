# Acquisition readiness — 4 December 2026

**BLOCKED for real acquisition and formal Phase 2C.** The offline software pilot can be reviewed at base `859d14e`. All 24 research groups have an inventory decision. The runner accepts 15 dataset selectors. Four build bounded HTTPS jobs (daily VIX, constituent candles, expired options and futures). Eleven import private, hash-pinned historical responses (contract masters, macro, FX, crude, global index levels, gold, institutional flows, corporate actions, RBI notices, historical official news and corporate announcements). Coverage within these groups is partial. No account or vendor dataset was used in cloud validation.

## Regression evidence

| Gate | Outcome | Command and observation |
|---|---|---|
|New acquisition regressions|PASS|`.venv/bin/python -m unittest discover -s tests -p test_acquisition.py -v` ran 17 tests, all passed.|
|CLI inventory|PASS|`.venv/bin/python acquisition.py --dry-run` produced 24 decisions, 15 implemented adapter selectors.|
|Private-manifest dry-run|PASS|One synthetic NSE VIX job for 2024-04-09 produced a manifest digest, a three-attempt limit and a 393,219-byte network cap; the requested store path did not exist afterwards.|
|Compilation and dependencies|PASS|`.venv/bin/python -m compileall -q acquisition.py acquisition_adapters.py tests/test_acquisition.py`; uv dry-run against requirements-acquisition.txt found all 12 packages already installed on Python 3.12.14.|
|Full regression|FAIL|`.venv/bin/python -m unittest discover -s tests -v` exited 1. Ran 138 tests, with 94 top-level results explicitly marked ok. Runner reported 60 errors including subtests and a loader error. Zero assertion failures or skips reported.|
|Actual data acquisition, pilot coverage and provider quotas|NOT RUN|Personal-laptop credentials, reviewed entitlement, original rights and a genuine independent plan approval are required.|
|Model and execution evaluation|NOT RUN|Outside the acquisition phase.|

Full-suite error breakdown: 44 missing historical warehouse lock errors; nine missing fee-reference file errors; one failed import of the fee-reference package; one missing frozen manifest and one consequential unbound local in the manifest test; four missing Phase 2C reports. The authenticated historical lock, original architecture manifests/reference contents and original review reports are restoration dependencies for independent regression. The new package list is specific to this runner and cannot substitute for a file whose historical bytes are part of warehouse identity.

The new tests cover scope and sealed-date refusal, source-specific permissions, zero cost, source isolation, retry-after persistence, interruption and resume, deduplication, lost checkpoints, response corruption, redaction, quarantine, clock and contract identity, session grids, archive checksum/period/vintage, institutional totals and dated public-release metadata. A hash or affirmative approval field requires trusted local source evidence. Synthetic results establish behavior for the tested layouts only.

## Remaining gates

* **BLOCKED — rights and products.** Upstox and Groww SDKs document routes. Current terms, account-specific history, timestamp conventions, field rights, quotas and zero-incremental cost need private verification. The price and policy websites could not be freshly verified here. Candidate public archives need individual licence and coverage review.
* **BLOCKED — missing coverage.** Historical constituent membership/weights, dedicated fixed-option and OI histories beyond the candle pilot, historical Greeks, executable quotes/depth, live news, historical event calendars and new session feeds have no dedicated collection selector. Existing registered cash sessions still govern the candle pilot. Fixed CE/PE identity and nullable OI are supported in expired-contract candles. Index futures, rebalances and settlement histories also remain incomplete. Each uncovered source needs authentic contracts, product documentation or original licensed files.
* **BLOCKED — expansion.** Frozen v1.1 specifies a bounded reviewed pilot. The master task requests broader acquisition infrastructure. This branch caps a plan at eight dated jobs and prevents new bulk and sealed acquisition. Larger scopes require genuine independent review and verified backup/custody first. Restore missing repository evidence before certifying the historical warehouse.
* **NOT RUN — private integration.** No live broker tests, Mac-specific dependency install, large historical transfer, genuine approval validation or new acquisition certification was performed. Review upstream schemas against authorized samples before operational use.

## Review files

PROJECT_UNDERSTANDING.md maps the mission, phase boundary and constraints. DATA_SOURCES.md records sources and unknowns. ACQUISITION_PLAN.md specifies manifests, caps and laptop operation. acquisition.py implements the CLI, approvals and durable pilot state. acquisition_adapters.py defines and validates routes and normalizes candidate observations. requirements-acquisition.txt shares the numerical lock and adds DuckDB. tests/test_acquisition.py contains synthetic tests. PROJECT_STATUS.md and this report record the disposition. Existing source and frozen architecture retain their prior bytes.
