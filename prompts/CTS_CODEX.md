# NIFTY AI PRO — CTS Codex review inbox

This is the stable review-instruction file. Always fetch the latest version of this file from GitHub at the beginning of a new review session. Do not execute an older cached assignment. Review only the explicitly identified task and exact revision below. The review branch holds instructions, not implementation changes. The supervisor may replace this assignment in a later conversation. No continuous polling or background work is requested.

## Current task: RESEARCH-006, revision 1

Independently review the exact proposed causal market-regime descriptors. The review concerns experimental software, not the profitability or validity of threshold-based trading signals.

- Repository: https://github.com/Mani520-sudo/nifty-ai-pro
- Exact complete patch (issue body): https://github.com/Mani520-sudo/nifty-ai-pro/issues/13
- Base: `9965e7c3c46a4041287710b9f4ad549559a8a9cc`
- candle_features.py: `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`
- trend_features.py: `25eece4643918df19182c8c35277b412cb6fdde9`
- volatility_features.py: `fe10dff6a35a61c3bb19dbf27b17fc88922e7645` (context only)

## Scope

Use only public source and synthetic inputs in a disposable workspace. Respect access restrictions. No credentials, unrelated files, confidential data, broker calls, fitting, holdout data, trades, purchases, services, source commits or merges. Do not change the proposed patch.

## Review procedure

1. Verify base and blobs, extract the complete diff from issue #13, record SHA-256 and LF normalization, run git apply --check and apply unedited in a detached checkout.
2. Independently calculate net return, signed path efficiency, volatility and shock energy contrasts, and every categorical state. Verify exact threshold comparisons and tie boundaries, priority/order, up/down/flat/sideways/choppy/mixed semantics, zero-reference and both-zero distinctions, missing warmup state, equal nonoverlapping volatility windows and preceding RMS shock baseline excluding the current return. Check that state labels are experimental descriptors, not fitted probabilities or trading advice. Probe any counterexamples, especially threshold representational differences.
3. Run all eight synthetic test methods: `python -B -m unittest discover -s tests -p 'test_regime_features.py' -v`, ideally CPython 3.12, pandas 2.3.3, NumPy 2.5.5. Run existing 34 candle/trend/volatility tests if feasible. Record actual versions, tests, commands and warnings. Verify no modifications to previous feature modules, admission, risk or active model schema.
4. Independently check subnormal and max finite prices, integers above 2**53, mixed/nullable data, exact output rounding and overflow, missing/invalid data, invalid thresholds including huge integers and floating neighbors, huge periods, empty schema and nullable strings, repeated/MultiIndex labels, scale invariance where mathematically applicable, UTC equivalence, one/five-minute gaps, IST midnight at native cadence, prefix invariance and future perturbation. No future bars or retrospective labeling.
5. Benchmark varying synthetic 75- and 375-bar sessions and multiple sessions with illustrative trend=10, volatility=10, shock=20 and explicit consistent thresholds. Record timing, memory if feasible and window complexity; compare direct window energy sums with earlier prefix approach only where meaningful. No production throughput claims. Distinguish numeric correctness from empirical regime usefulness.

## Required verdict and publication

Save the full review to `reviews/RESEARCH-006-r1.md` on branch `review/cts-results` using authorized GitHub write access. Commit only this Markdown report, preserve existing reports, and verify the file exists remotely. Return the report link and commit SHA. If already reviewed, publish the existing actual review rather than rerunning tests. If publication is restricted or unavailable, return the complete review in chat. No workaround.

Include explicit APPROVE / CHANGES REQUIRED / BLOCKED for this exact revision; verified base, blobs, patch digest; actual test evidence, independent numerical and causality findings, benchmarks, warnings, limits and provenance. Do not invent evidence or silently correct the patch. Full Mint acceptance remains separate. No source commits, merges or profitability claims.
