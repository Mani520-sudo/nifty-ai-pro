# NIFTY AI PRO — CTS Codex review inbox

This is the stable review-instruction file. Always fetch the latest version of this file from GitHub at the beginning of a new review session. Do not execute an older cached assignment. Review only the explicitly identified task and exact revision below. The review branch holds instructions, not implementation changes. The supervisor may replace this assignment in a later conversation. No continuous polling or background work is requested.

## Current task: RESEARCH-005, revision 1

Independently review the exact proposed volatility feature implementation. This is an experimental synthetic-only software review, not a trading or model-performance evaluation.

- Repository: https://github.com/Mani520-sudo/nifty-ai-pro
- Complete revision 1 patch: https://github.com/Mani520-sudo/nifty-ai-pro/issues/12 (issue body)
- Pinned research base: `e5826f0cc8107c95eb57711df31a7abd24af866a`
- Expected trend_features.py blob: `25eece4643918df19182c8c35277b412cb6fdde9`
- Expected candle_features.py blob: `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`

## Scope

Use only public source and synthetic inputs. Respect existing access restrictions. No unrelated files, confidential data, credentials, broker calls, fitting, sealed data, actual trading, purchases or new services. Do not commit the proposed source, change main, activate services or merge anything. Use a disposable workspace.

## Review procedure

1. Verify the exact base and both dependency blobs. Fetch the complete diff from issue #12, record its SHA-256 with the line-ending convention, and run git apply --check before applying it locally. No edits to the patch.
2. Inspect and independently verify the mathematical definitions: true range, SMA-seeded Wilder ATR, ATR/close, unannualized square root of summed squared simple returns, equal adjacent nonoverlapping realized-volatility window ratio, population Bollinger variance, standard deviation, upper and lower bands and relative width. Confirm undefined ratios for zero previous realized volatility, explicit parameters and exact warmups. Distinguish these features from centered volatility or trading signals.
3. Run all eight proposed test methods using pinned dependencies (ideally CPython 3.12, pandas 2.3.3, NumPy 2.5.5). Command: `python -B -m unittest discover -s tests -p 'test_volatility_features.py' -v`. Record versions, counts, warnings and actual outcomes. Run existing candle and trend tests if feasible.
4. Independently reproduce hand-calculated examples and probe edge cases: extreme/subnormal and constant prices, max finite price, integer precision beyond 2**53, mixed and nullable dtypes, negative or exactly zero lower bands, near-cancellation, square roots of tiny and huge rational numbers, Decimal context isolation, rounding near float64 boundaries and genuine output overflow. Check invalid parameters, enormous periods, missing/invalid price data, empty output and repeated/MultiIndex labels. Verify that the documented 80-digit Decimal approximation has no material correctness defect; do not infer an exact rounding guarantee.
5. Check one-minute and five-minute cadence, IST date reset even across one exact native interval, same-day gap reset, UTC equivalence, all-prefix invariance and perturbing future observations. Confirm no future data, implicit overnight gaps or silent missing-data imputation enter defined feature rows. Caller remains responsible for completed-bar, calendar, rights and as-of eligibility.
6. Benchmark synthetic 75-bar and 375-bar sessions and several sessions, with illustrative periods ATR=14, realized=20, Bollinger=20, multiplier=2. Include representative varying integer or float prices, not solely constant prices. Record runtime and peak memory where available, and examine growth of exact rational prefix sums and intermediate states. These are benchmark parameters only. Identify performance limits, without making production throughput claims.
7. Verify only the two new files are added and the active prediction schema, existing modules, risk and data-admission gates are unchanged. No profitability or model readiness claims.

## Required verdict and publication

Save your complete review as a new Markdown report at `reviews/RESEARCH-005-r1.md` on branch `review/cts-results`. Commit only that report using authorized GitHub write access. Do not modify earlier reports, the source proposal, instruction file, main or research branches. If publication is unavailable or restricted, return the complete review in chat. Return report link and commit SHA if published.

Include APPROVE / CHANGES REQUIRED / BLOCKED for the exact revision; verified base, blobs and patch digest; actual commands and versions; test counts and numerical results; benchmark conditions and results; concrete findings with reproductions; warnings, unexecuted checks, reviewer provenance and prior involvement. Do not silently fix the reviewed patch or invent evidence. Full Mint acceptance remains separate. No source commits or merges.
