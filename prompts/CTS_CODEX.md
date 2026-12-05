# NIFTY AI PRO — CTS Codex review inbox

Always fetch the latest instructions from this file at the beginning of a review session. Do not use older cached assignments. Review only the exact revision identified below. This branch holds instructions, not implementation changes. No continuous polling or background work is requested.

## Current task: RESEARCH-008, revision 2

Independent review of experimental prior-only support/resistance range descriptors, not a trading signal or validation of profitability.

- Repository: https://github.com/Mani520-sudo/nifty-ai-pro
- Complete proposed patch: https://github.com/Mani520-sudo/nifty-ai-pro/issues/15
- Pinned base: `3b8c2f3e5aa6bca2ae64e040b2d550c8b6787a97`
- candle_features.py: `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`
- trend_features.py: `25eece4643918df19182c8c35277b412cb6fdde9`
- warehouse_plan.py: `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1`

## Revision 2 targeted correction

Read revision 1 findings at https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-008-r1.md. The replacement patch retains the pinned base and price calculations. It derives IST civil dates from whole UTC seconds using Python datetime and the pinned IST ZoneInfo, and uses original UTC integer ticks for exact cadence checks. Explicitly rejects civil dates outside Python datetime's supported range. Verify intended changes and reproduce the four prior boundary fixtures across s/ms/us/ns and UTC/Kolkata/New York representations (48 cases). Independently probe lower ns bound, pre-epoch subsecond flooring, historical IST offsets, exact midnight, both cadences and one-nanosecond off-step, long gaps, and coarse timestamps outside supported UTC or IST civil range. Test that exact cadence is not truncated, prior-date history is never carried across midnight, and same-date valid history is retained. Run all eight new and 51 prior related methods, repeat independent oracle, causality and benchmarks. Author has not executed revision 2 tests. Record any remaining defects or limitations.

## Scope

Public source and synthetic inputs only in a disposable detached checkout. Respect access restrictions. No credentials, unrelated files, confidential data, broker requests, acquisition, training, holdout access, trades, purchases, service activation, source commits or merges. Do not edit the proposed patch.

## Review procedure

1. Verify pinned base and dependency blobs; extract the complete fenced diff from issue #15, normalize CRLF to LF and retain final LF; record byte length and SHA-256. Run git apply --check and apply unmodified. Confirm only level_features.py and tests/test_level_features.py are added.
2. Independently reconstruct each output using straightforward prior-window scans rather than monotonic queues. Check every prior-only min/max, exact signed distance, channel position, inclusive touches and categorical states. Probe gaps entirely over a level, equal and flat ranges, simultaneous touches, ties and expiration, tiny nonzero width, warmup and all close-state cases. The current candle must never enter its own prior reference range. Verify exact decisions even when float64 outputs coincide.
3. Test both native cadences, local-date and missing/non-native-step resets, timezone conversions and timestamp resolutions, repeated labels, empty schema, enormous lookbacks, mixed nullable and NumPy numeric dtypes, invalid bounds/columns/timestamps and parameters, subnormal and maximum floats, >2**53 integers, overflow/underflow and input nonmutation. Caller establishes actual availability, exchange admission and instrument lineage; no inference of calendar or point-in-time certification.
4. Run all eight proposed methods with python -B -W default -m unittest discover -s tests -p 'test_level_features.py' -v on the pinned stack (ideally CPython 3.12.14, pandas 2.3.3, NumPy 2.5.5). Run the previous 51 candle, pattern, trend, volatility, regime and multiframe tests. Report actual counts, versions, commands and warnings; distinguish whole-input rejection from valid-prefix causality.
5. Independently compare all prefixes and perturbed valid future suffixes at both cadences, including gapped paths. Specifically change the current candle and confirm its prior levels are unchanged while its distances/touches may change. Stress monotone, alternating, tied and randomized extrema with multiple lookbacks. Probe any counterexamples.
6. Benchmark synthetic complete and gapped 75/375-row sessions and multiple sessions, lookbacks 1, 5 and 30, reporting median timing, memory conditions and complexity. No claims of production throughput.
7. Verify active model schema, existing feature modules, risk and admission code unchanged. No predictive or profitability claims.

## Required verdict and publication

Save full review at `reviews/RESEARCH-008-r2.md` on branch `review/cts-results` using authorized GitHub write access. Commit only the Markdown review, preserve prior reports, verify the remote file, and return its link and commit SHA. If publication unavailable or restricted, return the complete report in chat instead.

Provide exact APPROVE / CHANGES REQUIRED / BLOCKED, verified provenance and digest, actual test evidence, independent reconstruction and causality findings, benchmark conditions, defects, warnings and unexecuted checks. No source commits or merges; full Mint acceptance and empirical predictive usefulness remain separate.
