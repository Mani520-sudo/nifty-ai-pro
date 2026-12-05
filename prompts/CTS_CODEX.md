# NIFTY AI PRO — CTS Codex review inbox

This is the stable review-instruction file. Always fetch the latest version of this file from GitHub at the beginning of a new review session. Do not execute an older cached assignment. Review only the explicitly identified task and exact revision below. The review branch holds instructions, not implementation changes. The supervisor may replace this assignment in a later conversation. No continuous polling or background work is requested.

## Current task: RESEARCH-007, revision 2

Independently review the exact proposed causal multi-timeframe aggregation and agreement helper. Experimental synthetic-only software review, not validation of a trading signal.

- Repository: https://github.com/Mani520-sudo/nifty-ai-pro
- Complete patch (issue body): https://github.com/Mani520-sudo/nifty-ai-pro/issues/14
- Pinned base: `980d0e7673df51566096db4e4c5a9990ba556db8`
- candle_features.py: `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`
- trend_features.py: `25eece4643918df19182c8c35277b412cb6fdde9`
- warehouse_plan.py: `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1`

## Revision 2 targeted correction

Read the previous independent verdict at https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-007-r1.md. Revision 2 is an uncommitted replacement patch on the same pinned base. Compare changes to the original revision if available; intended changes are UTC normalization of availability and UTC nanosecond decision arithmetic, plus one regression method. Independently reproduce all four reported delays (7510717876, 7510717877, 7510737676, 7510737677 seconds) on the 2024-04-09 03:46 UTC bar. Check early availability, exact cutoff equality, one-nanosecond lateness, actual UTC overflow, source and close timezone representation and mixed timestamp resolutions, including far-future coarse-resolution availability. Verify IST output/session geometry unchanged and that valid inputs near the absolute boundary are not rejected. Run all nine proposed tests plus the 42 related tests, repeat causality checks, record warnings and any scope changes. Do not infer approval merely from fixing the reported defect. Author has not executed revision 2 tests.

## Scope

Public source and synthetic inputs only, disposable detached workspace. Respect access restrictions. No unrelated files, confidential data, credentials, broker calls, acquisition, training, sealed holdout access, trading, purchases, service activation, source commits or merges. Do not edit the proposed patch.

## Review procedure

1. Verify pinned base and dependency blobs, extract the complete fenced diff from issue #14 with LF normalization and final newline, record SHA-256, run git apply --check and apply unedited. Verify only the two proposed files are added.
2. Independently reconstruct OHLC aggregation anchored to each registered exchange trading window. Test all four target widths from native one-minute bars and three supported widths from native five-minute bars; no fabricated one-minute prices. Require every constituent with close <= native evaluation close and available_at <= explicit decision cutoff. Probe missing or late latest bins, exact cutoff equality, out-of-order availability, late recovery, availability crossing sessions, long delay, incomplete final bins, off-grid timestamps and no older-bin fallback. Ensure no later closing bar enters a current decision even with long delay.
3. Verify direction and net returns from exact represented closes with lookback complete target bins, including all intervening bins. Independently test all-up/down/flat, mixed/conflict and missing agreement. Check warmup, gap/break/date reset, early/late special windows, regular partial 30-minute tail, unsupported native finer axis, registered closures and unresolved CAS rejection. Calendar assertions concern existing frozen code, not independent certification of real exchange hours. Source rights, actual version availability, one-instrument lineage and admission remain caller responsibilities.
4. Execute nine proposed test methods: `python -B -m unittest discover -s tests -p 'test_multiframe_features.py' -v` on pinned stack (ideally CPython 3.12, pandas 2.3.3, NumPy 2.5.5). Run the existing 42 candle/trend/volatility/regime tests if feasible. Report actual environment, commands, counts and warnings.
5. Independently test exact OHLC bounds, mixed and nullable numeric columns, beyond-2**53 integers, extreme float values and overflow, invalid parameters/delays, timezone representation and resolution, repeated labels, empty schema, huge lookbacks and timestamp overflow; test positional semantics, index preservation and input mutation. Perform all-prefix and future-price/availability perturbation checks for valid inputs at both native cadences, including missing and delayed bars. Document whole-input validation limits separately from causal values. Probe any counterexample.
6. Benchmark varying synthetic regular 375 one-minute and 75 five-minute rows, multiple sessions, and representative lookbacks 1 and 5, with missing/delayed bars where appropriate. Report timing, memory and complexity; no production throughput claims. Distinguish arithmetic and availability correctness from empirical predictive usefulness.
7. Confirm active model schema, existing modules, risk and admission remain unchanged; no inference that synthetic approval proves a tradable edge.

## Required verdict and publication

Save complete review at `reviews/RESEARCH-007-r2.md` on branch `review/cts-results` using authorized GitHub write access. Commit only the Markdown review report, preserve previous reports, verify remote file and return report link and commit SHA. If already reviewed, publish the existing actual report without rerunning. If publication is unavailable or restricted, return complete review in chat instead.

Include APPROVE / CHANGES REQUIRED / BLOCKED for exact revision, verified base/blobs/diff digest, test evidence, independent aggregation/availability/causality findings, benchmark conditions, concrete defects, warnings, unexecuted checks and reviewer provenance. Do not silently correct the patch or invent evidence. Full Mint acceptance remains separate. No source commits, merges or profitability claims.
