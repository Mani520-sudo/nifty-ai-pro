# RESEARCH-016 revision 1 — independent review

**APPROVE for opt-in synthetic point-in-time regime integration.** I found no correctness defect requiring a patch. All 111 requested tests passed. An independent exact-arithmetic oracle matched all seven descriptors, their missing-value masks and the separate readiness field across 1,238 synthetic decisions. The patch describes the visible price path. This review provides no estimate of predictive accuracy or profitability.

## Artifact reviewed

The assignment at inbox commit `fa9a3759d985d079c39da7b7856d33b9f394c389` identifies issue #23 and research base `e54ff1813c9ff48618ff75693a4a8c2a39c1c0c7`. I extracted the issue's fenced patch, normalized CRLF to LF and retained its final LF. Its 15,731 UTF-8 bytes have SHA-256 `c91d8528f3c3dd6e9710408b6b5f786a57d6fbb65424e46f32ec312c34049f93`. In a disposable detached checkout of the base, `git apply --check` passed and `git apply` applied those same bytes. [Issue and proposed patch](https://github.com/Mani520-sudo/nifty-ai-pro/issues/23) · [Approved volatility dependency review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/dbb3cf6a16b6286e0ea4d13c69b74e100e1c14aa/reviews/RESEARCH-015-r1.md)

| Path | Verified base blob | Reviewed blob |
| --- | --- | --- |
| `regime_features.py` | `0c971228fef09e253ee39d3ea7d79c938a41e498` | `bd5b306a399aa75e227962872e6f8624f17cb540` |
| `research_regime_integration.py` | New file | `67989f0e943df1c02f065587a246f409484a5012` |
| `tests/test_research_regime_integration.py` | New file | `01e9e4b51b311a0fb34e01946d6b72622ed4331c` |
| `research_volatility_integration.py` | `2ec61251f0797ab5c445a23492cee37632a42fa1` | Same |
| `tests/test_research_volatility_integration.py` | `8de53ce7c90034b1b3a54941c79c3d3ab428f5e9` | Same |

The first three paths account for the entire patch. The helper diff adds endpoint selection, validation of its mode, index slicing and documentation. The existing formulas and classification order are intact. The only caller of the new wrapper found in repository Python code was its synthetic test module.

## Independent oracle and decision boundaries

I generated 24 fixture builds with 954 decisions: 1- and 5-minute grids, a regular development session on 2024-04-09, both separate windows on 2024-03-02, and a validation session on 2025-02-01. The two full-length sessions used prefixes of up to 48 decisions here. I tested complete, randomly delayed and missing-plus-delayed bars with three different period sets, alternating optional context. Closes followed a seeded integer random walk with mixed signed/unsigned nullable OHLC types, repeated input index labels, mixed timezone representations and timestamp resolutions. The seed was `6813 + 37 * window_index + 3 * minutes + pattern_index` in the window order above, with the earlier split window first.

At each original cutoff the oracle scanned native slots forward, cleared its accumulated suffix on every missing or unreleased slot and compared the resulting ordered version IDs with trend history. It calculated directly from the represented prices and parameters using rational arithmetic. Net return used endpoint price ratio minus one. Signed efficiency divided endpoint displacement by total absolute movement. Volatility compared squared simple returns in adjacent, disjoint windows. Shock compared the latest squared return to the mean of preceding squared returns, excluding the latest. The oracle classified the states before rounding, using displacement and path comparisons and exact energy ratios. Comparisons covered the four float64 fields, including finite sign bits, all three nullable strings, per-field missingness and readiness. The oracle called neither the regime helper nor its classification functions.

The randomized builds produced 380 ready, 328 current-unavailable, 243 warmup and 3 mature undefined-contrast rows. They exercised every trend, volatility and shock label. A further 84 directed oracle builds covered 284 decisions. Among these checks:

- With closes `[64, 62, 76]`, net return equals 0.1875 and signed efficiency equals 0.75. Equality at both minima gave `up`. Moving either minimum one binary64 step higher gave `mixed`. The mirrored case gave `down`. On `[128, 133, 130]` the inclusive low-efficiency and small-move boundaries gave `sideways`. Lowering the small-move limit one step gave `choppy`, and lowering the efficiency cap one step gave `mixed`. A price path with no movement gave `flat`.
- `[64, 80, 90]` met contraction at exactly 0.5. `[64, 80, 120]` met both expansion and upward shock at exactly 2. Moving the respective thresholds one step outward gave `stable` or `ordinary`. Changing the last price to 40 met the downward shock boundary. Tests also distinguished zero baseline with upward or downward movement, two zero energies, and positive baseline with current energy zero.
- On `[2, 1, 2**52 + 1]` the exact return-magnitude ratio is `2**53`. Integer expansion and shock thresholds of `2**53 + 1` gave `stable` and `ordinary`. Their binary64 conversions gave `expansion` and `up`. On `[10, 11]` the exact return 1/10 fell below the represented Python float threshold 0.1, and exceeded the next lower float. These classifications matched even when the printed return concealed the difference.
- Readiness matures at a suffix length of `max(trend_period + 1, 2 * volatility_period + 1, shock_period + 2)`. An unavailable current bar gave seven missing fields. Warmup preserved every individually mature field. On `[1, 2, 3, 3, 3]`, changing the volatility and shock periods made either contrast independently undefined while the other stayed at −1. The associated zero/zero state was `flat` and readiness was `ready_undefined_contrast`.
- Checks covered positive subnormal prices, neighbors at maximum finite binary64, extremely long periods, and the inherited rejection of a lossy integer close even with empty decisions. All 274 invalid-specification probes rejected, including non-Python scalar types, bools, nonfinite or out-of-range thresholds, inconsistent orderings, and nonpositive or noninteger periods. The build signature requires all specifications explicitly. Returned values preserved the supplied ordinary integer and float types.

## Standalone compatibility and overflow

I loaded the standalone helper from the verified base blob as a separate module. On both cadences I compared every prefix of contiguous, multi-gap, single-row final segment and IST-midnight fixtures, including typed empties and repeated labels. Default and explicit false matched the pinned full output in 180 comparisons. Endpoint true matched the pinned final row or typed empty in all 90 comparisons, including index, dtypes, missingness and numeric signs. The helper rejected 28 non-Python-bool mode cases and matched the pinned error in 42 whole-input validation checks involving invalid historical closes or timestamps.

For a subnormal close followed by 1, requesting the overflowing one-step return failed in all six mode/cadence checks. A later finite endpoint succeeded in four same-segment or earlier-segment overflow cases. The default full call preserved the original overflow error. I also isolated an overflow in the integrated regime layer with closes `[2**-600, 1, 2**600, 2**600]`. The upstream volatility candidate succeeded at both cadences. The regime wrapper rejected the requested two-step return at the third decision. Delaying the first or third bar until the fourth cutoff admitted the full history and returned the finite fourth endpoint, without converting the unused third result. Moving each release one nanosecond later yielded the expected shorter suffix.

## Output contract and causality

The wrapper appended exactly four `float64` numeric fields and three `string[python]` market descriptors in the declared order, for 43 columns without context and 46 with context. I compared prior X columns, decisions, trend history and volatility history to a separately built prior candidate. I also checked schema and helper versions, schedule count, specs, lineage, context, input frames and original labels. Only the new history table carries `regime_readiness`. The seven new predictors contain no availability flags, provenance, parameters or outcome labels. The categorical market descriptors require an explicit training-only encoding design before model use.

With absent, enabled and typed-empty context, empty decisions and missing bars retained their schemas. Mutating each of the five output index names separately in 20 checks showed independent ownership on populated and empty results at both cadences. The index arrays passed pairwise memory-sharing checks. Duplicate original input labels were preserved separately from the unique decision IDs.

At 65 prefix boundaries I made 260 comparisons of all five tables. These covered dropping future inputs, adding valid future rows, shuffling context, and changing future prices, release times, version IDs or context values. An absent slot and one released just after cutoff produced identical visible results. Six delayed-bar cases restored the contiguous suffix exactly at release equality and deferred recovery to the next decision when one nanosecond late. Six context-revision cases preserved the earlier rows and regime descriptors while the admitted context value changed. In six independent P2 cases a future price flipped the direction label while all five feature-side tables matched through the label origin. Six malformed future OHLC batches rejected under inherited whole-input validation. Prefix invariance applies to valid inputs.

## Regression run and warnings

Linux x86_64, kernel 6.18.64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. All eleven installed package versions matched the pinned requirements lock. From the patched checkout I ran the combined suite once:

```sh
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v \
  test_research_regime_integration test_research_volatility_integration \
  test_research_trend_integration test_research_shape_integration \
  test_research_outcomes test_research_integration test_candle_features \
  test_candle_patterns test_trend_features test_volatility_features \
  test_regime_features test_multiframe_features test_level_features \
  test_external_context_features
```

**111 passed in 7.009 s** (6 proposed and 105 prior), zero failures, errors or skips. With repeated warnings enabled, the suite emitted 13,900 NumPy generic-timedelta deprecation warnings. Of these, 13,893 came from the inherited multiframe helper at lines 80, 106, 133 and 156. The other seven came from existing candle, volatility and multiframe tests. No warning originated in the three patch files. Independent oracle, standalone, causality, edge and benchmark logs contained no warnings.

## Synthetic replay cost

One fresh process per cell, one timed wrapper build per process, no warmup. Elapsed time uses the monotonic performance counter. RSS is the process peak including imports and fixture allocation. The benchmark used the test fixture's regular session, linear OHLC, context disabled, lookback 4, test-module shape/trend/volatility specs and regime periods (2, 2, 2). The complete fixture released bars one second after close with cutoff two seconds after close. The delayed and missing variants changed zero-based bar positions congruent to 2 modulo 17. Delays added three native intervals.

| Opportunities | Cadence | Availability | Sum of suffix lengths | Wall ms | Peak MiB |
| ---: | ---: | --- | ---: | ---: | ---: |
| 75 | 5 min | Complete | 2,850 | 600.38 | 70.9 |
| 75 | 5 min | Delayed | 2,295 | 512.04 | 69.5 |
| 75 | 5 min | Missing | 557 | 368.15 | 69.8 |
| 375 | 1 min | Complete | 70,500 | 7,203.76 | 71.5 |
| 375 | 1 min | Delayed | 58,521 | 5,968.00 | 71.0 |
| 375 | 1 min | Missing | 2,979 | 1,938.83 | 70.8 |

The wrapper indexes bar positions once. For each visible endpoint it selects, validates and scans its admitted suffix, constructs exact moves, returns, energies and path lengths, and computes the final descriptor windows. For fixed periods the added arithmetic operation count scales with the sum of suffix lengths, plus bar and decision bookkeeping. Dense replay visits D(D+1)/2 positions for D decisions. Rational-operation costs also depend on the bit lengths of prices, returns and intermediate sums. Temporary regime storage scales with the longest suffix, in addition to the output rows and bar map. The inherited trend history stores all admitted ID tuples, quadratic total ID references in the dense case. These single-run timings include the preceding feature layers and cannot establish production throughput.

## Scope of approval

The evidence supports this exact patch on public source and generated synthetic fixtures. Full Mint acceptance and recovery of the original warehouse and fee artifacts remain outstanding. Source admission, real-data training, predictive validation and profitability require separate evidence. The review used no real market data, sealed holdout, model fitting, broker activity or live signals.
