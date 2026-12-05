# NIFTY AI PRO — CTS Codex review inbox

Always fetch the latest version of this file before a new review. Review only the exact current revision. This branch is instructions only. No continuous polling or background work requested.

## Current task: RESEARCH-009, revision 2

Independent review of the external scalar context point-in-time selector. This is experimental software, not source admission, a validated predictor, or a trading signal.

- Repository: https://github.com/Mani520-sudo/nifty-ai-pro
- Exact proposed patch: https://github.com/Mani520-sudo/nifty-ai-pro/issues/16
- Pinned base: `264a63e10ae6bf389abc321235b15819ef58afe6`
- candle_features.py: `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`

## Revision 2 targeted correction

Read revision 1 findings: https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-009-r1.md. Revision 2 widens floating scalars directly to binary64, retaining exact integer conversion and existing dtype, missing-value and finite checks. Verify both signs of zero bit-for-bit for NumPy float16/32/64 and nullable Float32/Float64, including selected revisions changing zero sign, exact cutoff, repeated decisions, stale/missing payloads, source shuffling and future-version perturbations. Verify nonzero subnormals, maximum finite values, invalid/nonfinite values and integer halfway rounding remain correct. Compare the patch against revision 1, rerun the independent scan and all eight new plus 59 related tests, repeat causality and benchmarks, and report actual evidence. Author has not executed revision 2 tests. No other implementation change intended.

## Scope

Public source and synthetic inputs only in a disposable detached workspace. Respect access restrictions. No credentials, confidential data, unrelated files, broker requests, acquisition, real-data fitting, holdout access, trades, expenditure, service activation, source commits or merges. Do not modify the proposed patch.

## Procedure

1. Verify pinned Git objects. Extract exactly one fenced diff from issue #16, normalize CRLF to LF, retain final LF, record length and SHA-256. Run git apply --check and apply unmodified. Confirm only external_context_features.py and tests/test_external_context_features.py are added.
2. Independently reconstruct each decision by scanning all released versions and ranking by observation time then release time. Verify exact equality at cutoff and maximum age, one-ns late release and staleness, out-of-order releases, old-period revisions arriving later, same-release ties across periods, same-observation revisions, duplicate pair rejection, no eligible observation vs stale states, no stale fallback and no future observations. Check both ages, position provenance and missing mask.
3. Exercise all four datetime resolutions across multiple zones, negative epoch, earliest/latest ns ticks, extreme coarse-resolution ticks and very long ages using an integer oracle. Check zero and enormous max age, nondecreasing duplicate decisions, repeated labels, row-order changes (source positions deliberately positional), invalid or missing data, numeric allowlist, signed/zero values, float limits, large-integer rounding, empty inputs/output schema, input nonmutation and batch validation. Do not narrow times to pandas nanoseconds or assume local civil dates.
4. Independently compare decision prefixes, future version appends, and valid future price/release perturbations (preserving source row positions for provenance checks). Confirm that future information cannot alter earlier output values on valid inputs. Include independently constructed adversarial and randomized fixtures.
5. Run eight new tests with python -B -W default -m unittest discover -s tests -p 'test_external_context_features.py' -v; run all 59 prior related tests. Prefer pinned CPython 3.12.14, pandas 2.3.3, NumPy 2.5.5. Report actual commands, versions, counts and warnings.
6. Benchmark varying source and decision counts, including intraday and larger synthetic sequences, revisions, unsorted observations and missing/stale cases. Report timings, memory measurement conditions, complexity and limitations. No production throughput claims.
7. Verify model schema, existing features, risk and admission code unchanged. Source identity, actual version availability, permitted rights and decision cutoffs remain caller responsibilities. No acquisition or predictive performance claims.

## Required verdict and publication

Save complete review at `reviews/RESEARCH-009-r2.md` on branch `review/cts-results` using authorized GitHub write access. Commit only the Markdown review, preserve prior reports, verify the remote file and return link and commit SHA. If publication unavailable or restricted, return complete report in chat instead.

Provide exact APPROVE / CHANGES REQUIRED / BLOCKED with verified base, blobs, patch digest, actual test results, independent findings, causality, benchmark conditions, concrete defects, warnings and unexecuted checks. Full Mint acceptance, real-data admission and empirical usefulness remain separate. Author has not executed proposed tests.
