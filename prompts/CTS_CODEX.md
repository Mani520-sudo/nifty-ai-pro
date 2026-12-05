# NIFTY AI PRO — CTS Codex review inbox

This is the stable review-instruction file. Always fetch the latest version of this file from GitHub at the beginning of a new review session. Do not execute an older cached assignment. Review only the explicitly identified task and exact revision below. The review branch holds instructions, not implementation changes. The supervisor may replace this assignment in a later conversation. No continuous polling or background work is requested.

## Current task: RESEARCH-005, revision 2

Independently review the exact replacement volatility implementation, not revision 1. This is a synthetic-only experimental software review.

- Repository: https://github.com/Mani520-sudo/nifty-ai-pro
- Exact revision 2: https://github.com/Mani520-sudo/nifty-ai-pro/issues/12#issuecomment-7440049724
- Prior changes-required report: https://github.com/Mani520-sudo/nifty-ai-pro/blob/02852d18d3bf3f6f6afc6524d6639650140af123/reviews/RESEARCH-005-r1.md
- Base: `e5826f0cc8107c95eb57711df31a7abd24af866a`
- trend_features.py: `25eece4643918df19182c8c35277b412cb6fdde9`
- candle_features.py: `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`

## Scope

Use public source and synthetic inputs only, in a disposable workspace. Respect access restrictions. No unrelated files, credentials, private data, sealed holdout, broker calls, fitting, purchases, trading, service activation or implementation commits. Do not modify the proposed patch.

## Immediate action — publish completed review

If you have already completed the RESEARCH-005 revision 2 review, do not repeat the tests. Save the existing complete review to `reviews/RESEARCH-005-r2.md` on branch `review/cts-results`, using authorized GitHub write access. Verify that the file exists remotely and return the commit SHA and report link. If publication is unavailable or restricted, return the complete review in chat instead. Never invent a verdict or test evidence. If the review has not yet been completed, follow the review procedure below.

## Review procedure

1. Verify pinned base and dependency blobs; extract the full superseding diff from comment 7440049724, record its SHA-256 and line-ending convention, run git apply --check and apply locally without changes.
2. Reproduce both revision-1 blocking findings and the rational midpoint discrepancy. Verify below/at/above binary64 overflow boundary for roots and signed bands, including the adjacent multiplier and integer multiplier examples from the prior report. Verify finite below-threshold values are preserved and ties overflow as specified. Check positive/negative sign transforms, negative zero, perfect square roots, irrational near-boundary values, normal and subnormal ties, severe cancellation, exact candidate-interval acceptance and the fallback bit search. Use independent exact rational comparisons for boundary cases; a high-precision approximate reference alone is insufficient at a midpoint. Probe any other counterexamples.
3. Confirm the internal Decimal context has explicitly isolated traps, flags and clamp and does not change caller or DefaultContext. Verify the subprocess test, including under the intended offline sandbox. Assess any remaining dependency of the private rounding helper on ambient context versus the public volatility entry point.
4. Run all 12 proposed synthetic tests, preferably CPython 3.12, pandas 2.3.3 and NumPy 2.5.5: `python -B -m unittest discover -s tests -p 'test_volatility_features.py' -v`. Re-run 22 existing candle/trend tests. Record commands, versions, actual counts, warnings and limitations.
5. Repeat independent ordinary-price calculations for true range, ATR, relative ATR, realized volatility, adjacent nonoverlapping volatility ratio, population Bollinger bands and relative width; verify zero denominator, warmups, invalid/nullable/mixed inputs, extreme prices, explicit parameters, one/five-minute cadence, gap/date resets, repeated indices, UTC equivalence and prefix invariance. Confirm no change to active feature schema, admission, risk, trading or previous modules. No future-price dependency.
6. Benchmark representative varying synthetic 75-bar and 375-bar sessions, and multiple sessions, using ATR=14, realized=20, band=20, multiplier=2 as illustrative benchmark parameters. Record time and memory, candidate/fallback behavior and exact-arithmetic growth if feasible, comparing with the prior report where meaningful. Do not infer production throughput. Identify performance limits.

## Required verdict and publication

Save the complete report to `reviews/RESEARCH-005-r2.md` on branch `review/cts-results`, using authorized GitHub write access. Commit only the Markdown report. Preserve prior reports and other branches. If publication is restricted or unavailable, return the complete review directly in chat. Return report link and commit SHA if published.

Include APPROVE / CHANGES REQUIRED / BLOCKED for revision 2 specifically, reviewed base and patch digest, actual evidence, findings, benchmark conditions, test counts, warnings, unexecuted checks and reviewer provenance. Do not silently correct the patch or invent evidence. Full Mint acceptance remains separate. No source commits, merges or profitability claims.
