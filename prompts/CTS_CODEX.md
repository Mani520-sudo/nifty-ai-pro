# NIFTY AI PRO — CTS Codex review inbox

This is the stable review-instruction file. Always fetch the latest version of this file from GitHub at the beginning of a new review session. Do not execute an older cached assignment. Review only the explicitly identified task and exact revision below. The review branch holds instructions, not implementation changes. The supervisor may replace this assignment in a later conversation. No continuous polling or background work is requested.

## Current task: RESEARCH-004, revision 2

Act as an independent software and numerical-methods reviewer. Review the exact public GitHub proposal below. Do not implement additional changes, commit code, merge a pull request, or activate any service.

- Repository: https://github.com/Mani520-sudo/nifty-ai-pro
- Issue: https://github.com/Mani520-sudo/nifty-ai-pro/issues/11
- Exact superseding revision 2: https://github.com/Mani520-sudo/nifty-ai-pro/issues/11#issuecomment-7439573460
- Prior CHANGES REQUIRED review: https://github.com/Mani520-sudo/nifty-ai-pro/issues/11#issuecomment-7439448620
- Pinned base commit: `5d1643201fd79e9ecbffb7f7ee8890dd60d6c722`
- Expected `research.py` blob: `b3bb822879e2449ae671596c0e3a55c3e23c108c`
- Expected `candle_features.py` blob: `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`

## Scope and environment

Use only the public repository and synthetic inputs. Do not access or disclose unrelated files, credentials, private market data, personal tokens, local machine identity or sealed holdout data. No broker requests, model training, real trades, purchases or new services. Respect existing access restrictions; report unavailable checks accurately.

## Review procedure

1. Fetch the exact pinned base and verify the two source blobs. Retrieve the full superseding unified diff from comment 7439573460. Confirm that revision 2 is the patch under review, rather than revision 1. Use a disposable isolated workspace. Run `git apply --check` before applying the diff locally; never push it.
2. Inspect the exact rational arithmetic implementation, including SMA seeding, EMA recursive weights, MACD, signal and histogram, Wilder RSI, fractional ROC, and path efficiency. Check that rounding occurs only at output, warmups are NaN, and genuinely unrepresentable results fail safely.
3. Reproduce the original failures: strictly rising minimum-subnormal closes must yield RSI 100, constant minimum-subnormal closes must preserve their EMA and yield zero MACD, and constant maximum-finite float64 closes must not overflow. Verify the mixed subnormal gain/loss case, and retain rejection of genuinely unrepresentable ROC.
4. Run all ten proposed synthetic test methods on the pinned dependency stack, ideally CPython 3.12, pandas 2.3.3 and NumPy 2.5.5. Record actual versions, command, pass/fail counts and warnings. Suggested command: `python -m unittest discover -s tests -p 'test_trend_features.py' -v`. If possible, run the existing candle geometry and pattern tests too.
5. Independently verify ordinary hand-calculated indicator values and extreme signed MACD, period-one behavior, oversized periods, invalid or missing inputs, UTC equivalence, repeated index labels, session boundaries and gaps. Repeat the earlier prefix-invariance checks. Check exact subnormal outputs without tolerances that hide underflow. Confirm that no feature depends on future bars or whole-segment scaling.
6. Benchmark representative synthetic sessions, including 75 five-minute bars and 375 one-minute bars, with reasonable research periods (for example fast=12, slow=26, signal=9, RSI=14, ROC=10, efficiency=10). These are benchmark parameters, not recommended trading settings. Record elapsed time and memory if available; inspect growth of rational numerators/denominators, runtime and memory across multiple sessions. Do not claim production throughput or silently optimize the proposal.
7. Verify that the patch adds only the experimental module and its tests. Check that it does not change the active feature schema, shared validation, data admission, risk gates, or trading behavior. No profitability or model-readiness claims are permitted from synthetic tests.

## Required verdict

Save the complete review as a new Markdown report at `reviews/RESEARCH-004-r2.md` on branch `review/cts-results` in this repository. Use the existing branch, not main or the research branch. Commit only the review report using your available authorized GitHub write access; do not commit the candidate implementation, alter other reports or merge anything. If publication is unavailable or restricted, return the review directly in this chat rather than attempting a workaround. Return the report link and commit SHA if published. Include:

- `APPROVE`, `CHANGES REQUIRED`, or `BLOCKED` for **RESEARCH-004 revision 2** specifically.
- Verified base SHA, reviewed revision/comment, blob checks and patch applicability.
- Actual test results, independent reproductions, numerical findings, benchmark conditions/results, and any warnings.
- Blocking and nonblocking findings, with minimal reproductions and suggested corrections where relevant.
- Unexecuted checks, environment limitations and reviewer provenance, including any prior involvement with the code.

Approve only if the exact proposed revision meets its correctness requirements. Do not invent evidence, treat a passing subset as a full regression, or silently edit the patch. The full Mint research acceptance run remains separate. Only the Markdown review report may be committed to the results branch; no source-code commits or merges.
