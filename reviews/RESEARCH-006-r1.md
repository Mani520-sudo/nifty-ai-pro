# RESEARCH-006 revision 1 · Independent review

**APPROVE** the exact issue #13 patch as an experimental implementation of causal, close-based descriptors. All 42 targeted tests passed. An independent row-by-row calculation agreed on every checked numerical result, state and warmup. The seven output columns describe the observed path ending at each completed bar. Empirical usefulness, threshold calibration and full Mint acceptance remain open. [Reviewed proposal](https://github.com/Mani520-sudo/nifty-ai-pro/issues/13)

## Provenance and scope

Reviewed the public issue body updated at `2026-12-05T15:21:13Z` using synthetic inputs in a detached disposable checkout. The review assignment came from `prompts/CTS_CODEX.md` on `review/cts-codex`.

| Verified object | Git object ID |
|---|---|
| Detached base | `9965e7c3c46a4041287710b9f4ad549559a8a9cc` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| trend_features.py | `25eece4643918df19182c8c35277b412cb6fdde9` |
| volatility_features.py (context) | `fe10dff6a35a61c3bb19dbf27b17fc88922e7645` |

Extracted the single fenced diff from the JSON-decoded issue body, excluding both fence lines and retaining the final LF. The body contained no CR characters, so CRLF-to-LF normalization changed zero bytes. The 17,081-byte UTF-8 patch had SHA-256 `2e1863522f57e5b594b02a3db0b7a711781c58bbd54824d92ba62f8f9c63c503`.

Verified the base with `git rev-parse HEAD` and the blobs with `git ls-tree HEAD`. Both `git apply --check ../r1.diff` and `git apply ../r1.diff` succeeded. After testing, `git apply --reverse --check ../r1.diff` succeeded, `git diff --exit-code HEAD` was clean and `git status --short` listed exactly the two additions, `regime_features.py` and `tests/test_regime_features.py`. Only the new test imports the module. Earlier features, admission, risk and the active model schema have no changes. No source commit, merge, market data, fitting or broker access formed part of the review.

## Semantics and boundary results

| Axis | Independent calculation | Observed decision |
|---|---|---|
| Trend | After T returns, net is last/first − 1. Signed efficiency is (total rises − total falls)/(total rises + total falls), with zero for a motionless path. | A motionless path is flat. A moving path meeting both magnitude and efficiency minima is up or down. At or below the chop ceiling, a net magnitude at or below the sideways ceiling is sideways, otherwise choppy. Remaining paths are mixed. A round trip with movement is sideways. |
| Volatility | Compute mean squared simple returns over the most recent V returns and the immediately preceding V. Their equal lengths allow either sums or means in the contrast. First output is at close offset 2V. | For positive reference energy, current/reference at or below contraction² is contraction, at or above expansion² is expansion, and intermediate ratios are stable. With zero reference the state is flat for zero current, otherwise expansion_from_zero. |
| Shock | Compare the last squared simple return with the mean of the preceding S squared returns. First output is at close offset S+1. | With a positive baseline, meeting or exceeding the squared multiple is up or down according to the last return. Smaller moves, including zero, are ordinary. Zero baseline yields up_from_zero, down_from_zero or flat. |

Both energy contrasts equal (current − reference)/(current + reference). One-sided energy gives +1 or −1. Two zero energies give a missing contrast and a known flat state. Before the required window exists, both the measurement and the state are missing. For closes 10, 20, 30, 15, 30 and V=S=2, the disjoint volatility windows each have energy 5/4, giving contrast 0 and stable. The last return is +1 and the prior RMS is 1/2, so a shock multiple of 2 gives up at equality and a contrast of 3/5.

Tested the representable float immediately below, at, and immediately above each decision boundary. The table gives the observed sequence as the **threshold** increases. All other parameters remained consistent.

| Threshold | Synthetic closes | Pivot | States below / at / above |
|---|---|---:|---|
| trend_min | 8, 12, 12 | 0.5 | up / up / mixed |
| efficiency_min | 32, 53, 50 | 0.75 | up / up / mixed |
| chop_max | 32, 42, 36 | 0.25 | mixed / choppy / choppy |
| sideways_max | 64, 76, 68 | 0.0625 | choppy / sideways / sideways |
| contraction | 10, 20, 30 | 0.5 | stable / contraction / contraction |
| expansion | 8, 10, 5 | 2 | expansion / expansion / stable |
| shock_multiple | 8, 10, 5 | 2 | down / down / ordinary |

Two cases explain how displayed numbers can mislead a downstream caller.

- For closes 10 and 11 the exact net return is 1/10. Its displayed binary64 value equals the Python float literal `0.1`, which lies just above the exact return. With trend period 1 the state was mixed at that literal and up at `nextafter(0.1, 0)`. Comparing the rounded output to the configured threshold would give the wrong answer at the literal.
- With unsigned integer closes 1 and 2⁵³+1, net return is exactly 2⁵³. The state was up at the integer threshold 2⁵³, mixed at the integer 2⁵³+1, and up at `float(2**53+1)`. Conversion to float loses the unit before the function receives the last threshold.

## Execution and independent evidence

Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. Executed the following in the patched checkout using the pinned interpreter. Each invocation exited successfully.

```sh
python -B -W default -m unittest discover -s tests -p 'test_regime_features.py' -v
python -B -W default -m unittest discover -s tests -p 'test_candle_features.py' -v
python -B -W default -m unittest discover -s tests -p 'test_candle_patterns.py' -v
python -B -W default -m unittest discover -s tests -p 'test_trend_features.py' -v
python -B -W default -m unittest discover -s tests -p 'test_volatility_features.py' -v
```

Counts in order were 8, 8, 4, 10 and 12. The new tests emitted no warnings. Existing tests emitted NumPy generic-timedelta deprecation warnings at `test_candle_features.py:103` and `test_volatility_features.py:75` and `:77`.

A disposable independent harness invoked the public `regimes` function with `PYTHONPATH=review python -B -W default independent.py`. It rebuilt each window from represented prices, accumulated rises and falls separately, and formed ratios of the two independently computed mean squares. Each finite output was checked against the exact rational midpoints to its adjacent binary64 values, including even-significand ties and the sign of zero. The run covered 22 seeded 33-close paths (seed 613) with differing periods, plus directed fixtures. Across 1,176 row evaluations, all 3,457 finite measurements, 1,247 missing measurements, 2,557 present labels and 971 missing labels agreed. All 17 axis-specific labels occurred. Additional checks included the following.

- **Extremes and rounding.** Tested minimum subnormals, maximum finite prices and adjacent values, nullable UInt64 inputs close to 2⁶⁴, and half-way net returns 2⁵³+1 and 2⁵³+3. They rounded to 2⁵³ and 2⁵³+4 respectively. For closes twice the smallest subnormal, maximum finite, then the smallest subnormal, signed efficiency correctly rounded to negative zero. An overflowing net return raised ValueError. With a longer trend warmup, the same extreme prices still produced bounded energy contrasts without losing the intermediate energies to overflow.
- **Input contract.** Compared NumPy float16/32/64 and pandas nullable integer and floating columns. Unused mixed-type columns, including missing values, left results intact. An object close column containing mixed Python numeric types was rejected, as were missing nullable closes, zero, negative, infinite, complex, string and Boolean prices. Tested missing/duplicate columns, unordered, duplicate, naive and missing timestamps. The harness observed 101 expected ValueError rejections across price, timestamp and parameter cases.
- **Thresholds and periods.** Tested inconsistent/equal bounds, wrong scalar types, nonfinite and negative values, and `10**400` in each threshold. Valid nearest neighbors on either side of one where allowed, and a positive subnormal contraction, were accepted. Individually setting each period to `10**400` left only that axis in warmup. Empty results retained four float64 columns, three nullable Python-backed string columns and the input index.
- **Time and causality.** At 1- and 5-minute cadence, crossed IST midnight with exactly one native step, then independently introduced a missing native bar that same day. Each boundary restarted warmup. UTC representations gave identical results, repeated MultiIndex labels retained their positions and inputs compared equal to deep copies. All 56 prefix comparisons (including empty and complete prefixes) and 56 suffix-perturbation comparisons passed. The harness emitted a NumPy generic-timedelta deprecation warning at the synthetic gap-construction line for each cadence. An initial harness run also warned on assigning an empty list to an integer suffix. Skipping that empty assignment removed the warning. The checks use valid completed closes; input validation and overflow rejection operate on the entire call.
- **Price transforms.** Exact positive rescalings by the smallest subnormal, 2⁻⁵⁰⁰ and 2⁵⁰⁰ preserved all outputs on a representable integer path. Reflecting the path about its starting price reversed both signed trend measurements and exchanged directional trend states where applicable. Return-energy comparisons are evaluated from each path's actual preceding price.

## Synthetic timing and memory

Ran `PYTHONPATH=review python -B -W default benchmark.py` on varying synthetic integer closes. Each session began its walk at 200,000 with deterministic uniform integer steps from −73 through +73 (seed 613 plus bars per session). Each session began at 09:15 IST on a distinct date. Trend, volatility and shock periods were 10, 10 and 20. Thresholds were sideways_max=0.01, trend_min=0.02, chop_max=0.25, efficiency_min=0.75, contraction=0.5, expansion=2 and shock_multiple=2. These settings are illustrative. Each row used a warmup call, five timed calls with garbage collection before timing, and a separate tracemalloc peak measurement. Input construction was outside timing. Memory is traced peak allocation during the call, in KiB.

| Bars per session | Sessions | Cadence | Whole function median ms | Range ms | Peak KiB |
|---:|---:|---:|---:|---:|---:|
| 75 | 1 | 5 min | 6.37 | 6.18–9.89 | 59.4 |
| 75 | 4 | 5 min | 20.56 | 20.03–35.47 | 133.8 |
| 375 | 1 | 1 min | 30.26 | 29.44–30.78 | 271.0 |
| 375 | 4 | 1 min | 113.57 | 112.47–120.74 | 653.6 |

Compared only the common energy-sum operation with the cumulative approach used by the earlier volatility module. Both kernels received identical precomputed rational squared returns from the first session, retained the same three sums at each fully eligible row and produced exactly equal tuples. The prefix timing includes building the cumulative sums.

| Bars | Direct windows median ms / peak KiB | Prefix differences median ms / peak KiB |
|---:|---:|---:|
| 75 | 1.93 / 36.9 | 0.86 / 62.9 |
| 375 | 12.11 / 243.3 | 18.32 / 642.9 |

For N bars and volatility/shock periods V and S, the patch performs O(N(1+V+S)) rational operations in the fully warmed case, including two V-length sums and one S-length sum per row. Trend uses an absolute-path prefix and constant operations per eligible row. It stores O(N) row/output entries and uses temporary window slices; exact integer bit lengths affect both time and bytes. The earlier energy prefix takes O(N) rational additions/subtractions, but its intermediate denominators can incorporate the entire segment. On these inputs, the prefix had the lower median time for 75 bars and direct sums for 375; direct sums used less traced memory in both. These timings do not establish production throughput or empirical regime quality. The broader repository suite, downstream model evaluation and full Mint acceptance were outside this review.
