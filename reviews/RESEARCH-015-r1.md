# RESEARCH-015 revision 1 — Synthetic point-in-time volatility integration

**APPROVE** for the opt-in synthetic volatility extension and the shared helper’s endpoint mode. All **6 proposed and 99 previously reviewed tests passed** in one final run. The independent oracle matched all ten volatility fields, their missing-value masks, the state and the ordered dependency IDs across **954 randomized decisions**. No defect requiring correction was found.

Two boundary results matter for downstream use. A mature ratio stayed missing when the preceding window had exactly zero return energy. A defined ratio small enough to round to zero stayed ready. In all four delayed-release overflow probes, the wrapper returned the finite current endpoint and preserved the earlier decision rows. Genuine overflow at a requested endpoint continued to raise an error.

## Artifact identity and scope

I fetched the assignment at `19861f6d56dc5eaf8ccd7226422abf4f0337e892` and issue 22, updated 2026-12-05 17:21:36 UTC. I extracted the sole fenced UTF-8 diff, normalized CRLF to LF and retained its final LF. The result was **15,037 bytes**, SHA-256 **`029faf0fed68291402811218720f1cdb13cd5f2ab023c92872a9534b7b0d3d60`**. Both `git apply --check` and unmodified `git apply` succeeded in a fresh detached checkout. [Issue 22](https://github.com/Mani520-sudo/nifty-ai-pro/issues/22) · [Approved trend review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/338331d8d50b1fd125f58c2c37f89c57b14bd531/reviews/RESEARCH-014-r2.md)

| Verified object | Git object ID |
|---|---|
| Research base | `79efba8ba377c9e2bddbc3c980fdb4685c769ba5` |
| volatility_features.py, before | `fe10dff6a35a61c3bb19dbf27b17fc88922e7645` |
| research_trend_integration.py | `1659c9c2fe4efaa005e43ade289a4b3c97d6e659` |
| tests/test_research_trend_integration.py | `b88346c89bdf7c62682e0c18edad86352053acb7` |
| trend_features.py | `633e5a83c1f19f1a145c96115be71637c3ea0047` |
| volatility_features.py, after | `7cd92b1bf73b40fcc81565762d394f373dedbab0` |
| Added research_volatility_integration.py | `2ec61251f0797ab5c445a23492cee37632a42fa1` |
| Added tests/test_research_volatility_integration.py | `8de53ce7c90034b1b3a54941c79c3d3ab428f5e9` |

The sole modified base file was the volatility helper. Its diff adds the strict boolean mode, selects the last contiguous segment and endpoint for emission, and returns the corresponding index slice. Whole-frame input validation precedes selection. True range, smoothing, return energy, band formulas and the rounding code retain their original definitions. The two added files were the only other changes. No existing caller referenced the wrapper. The existing P1, P2, shape, trend, baseline, warehouse and risk paths retained their base versions.

## Independent reconstruction

For each cutoff I scanned scheduled native closes forward from the fixture's registered opening. Every absent or still-unreleased slot cleared the accumulated suffix. I checked the surviving version IDs in order against the trend history and calculated the volatility fields directly from the represented OHLC values in that suffix. The expected results used no production selection, indicator or rounding helper.

| Field group | Independent calculation |
|---|---|
| True range, ATR, ATR fraction | The first range is high minus low. Subsequent ranges are the span of high, low and previous close. ATR seeds from the first period’s mean, then uses Wilder’s weight 1/period. ATR fraction divides by the current close. |
| Realized volatility and ratio | Square each simple close-to-close return as a rational. Take the square root of the sum over the latest complete window. The ratio uses the square root of current energy divided by the preceding, nonoverlapping equal-length window’s energy. Zero preceding energy leaves the ratio undefined. |
| Bollinger middle, standard deviation, upper, lower and fractional width | Compute the mean and the population variance from squared deviations within the closing-price window. Use the exact multiplier for the two bands and width. Round each final result independently. |

For rational square roots I used integer square roots of numerator and denominator. For irrational roots I enclosed the root between adjacent fixed-point rationals, applied the exact offset and signed scale to both bounds, and refined until both rounded to the same binary64 value and sign. This checks cancellation, signed zero and the effects of independently rounding a band or its width.

The 24 randomized builds crossed both native cadences, four registered windows and three availability patterns. They covered up to 48 decisions of the ordinary 2024-04-09 and validation 2025-02-01 sessions, plus both complete 2024-03-02 split windows. The seed was `2731 + 37*window_index + 3*native_minutes + pattern_index`, with windows ordered ordinary, first split, second split, validation. High and low varied independently around the generated close. Availability patterns covered complete inputs, delayed releases, and delays with missing slots. Volatility parameter sets in constructor order were `(3,2,4,2)`, `(1,1,2,0.375)` and `(6,3,5,3)`.

All **9,540 volatility cells** matched, comprising 4,477 finite values and 5,063 missing values. The 954 rows comprised 330 ready, 223 warmup, 349 current-unavailable and 52 mature with undefined ratio. Individual warmups and finite-value signs matched. A further **34 adversarial builds covering 138 rows** matched the same oracle.

## Numeric, compatibility and causal checks

- **Overflow at the decision.** I used adjacent floats at the top of the binary64 range to make the requested upper band overflow while the upstream trend call succeeded. Both cadences correctly raised a volatility error. Delaying either of the first two candles until the third cutoff instead gave four finite recovered endpoints. The earlier prefix, its states and its dependencies matched exactly. Releasing the delayed version one nanosecond later retained the shorter visible suffix. Standalone full-table calls also rejected earlier requested overflow in the same or a previous segment, while endpoint mode returned the finite last row. All six standalone genuine-endpoint controls raised errors.
- **Precision and eligibility.** With closes 1 and 3, the integer multiplier `2**53+1` yielded an upper band of `2**53+4`. Explicitly converting the multiplier to float before the call yielded `2**53+2`. This distinguishes exact integer preservation in the calculation as well as the returned spec. An integer high one tick above 2⁵³ gave true range 1 with an exactly representable close. A lossy integer close was rejected even for an empty decision prefix, consistent with the trend family’s inherited close restriction. An explicit subnormal-price case produced a negative lower band rounded to negative zero. Periods up to 10²⁰⁰ retained warmup masks. Warmup took precedence while ATR was immature even when both realized windows had elapsed. Restricting the caller’s Decimal precision and enabling an Inexact trap preserved the results and caller settings.
- **Shared helper.** I loaded the base helper from its verified Git blob and compared it with the candidate on 90 cases across both cadences. Omitted mode and explicit False each matched the full pinned table exactly. True matched its final row, including index, dtypes, missing values and signs. Cases included typed empties, singletons, gaps, multiple segments and a date change at native cadence. There were 28 expected invalid-mode rejections and 36 matching earlier-input validation errors across call modes. Earlier invalid OHLC, missing data and malformed timestamps remained visible to validation.
- **Schema and ownership.** All base predictor cells, decision metadata and trend history matched separate calls to the pinned trend wrapper. The 36/39-column schemas appended ten float64 fields in the declared order. The candidate carried `synthetic-candidate-frame-volatility-v1` and appended `contiguous-volatility-v1` to the prior helper versions. Parameters retained their explicit values and multiplier type outside X. The new history table contained only the Python-backed string volatility state. The ordered version IDs were available in trend history. Decision IDs, provenance and labels stayed out of predictor columns. Typed empties, context off/on/enabled-empty, signed context zero, repeated source and decision labels, original labels and input nonmutation were checked. Sixteen ownership probes independently renamed each of the four output indexes on empty and populated builds. All retained the other tables’ reset keys. The populated indexes had separate storage. Invalid specs and parameters produced 252 expected rejections across populated, empty-prefix and unavailable-only inputs.
- **Causality.** At all 65 cuts of six short regular and split-window paths, I compared X, decision metadata, trend history and volatility history. The 260 exact four-table comparisons covered visible-only inputs, full future appends, changed unreleased prices/IDs/releases, context shuffling and revisions, and insertion of an absent slot released after cutoff. Six recovery pairs distinguished release at equality from release one nanosecond later. An unreleased dependency and an absent one agreed through the original cutoff. In six context-revision probes, the earlier negative zero persisted until the new value was visible, and volatility fields and state remained invariant to context. Six invalid future OHLC rows rejected the batch as documented.
- **Outcome separation.** In six alternate immutable fixtures, a later price changed its own volatility band and flipped the earlier P2 direction target. All four feature-side tables agreed through the label origin. Calling the volatility wrapper on identical inputs also preserved the separate P2 label table.

## Final regression and benchmark

The requested suites ran once on the final candidate using Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. All 11 package versions in the base lock matched the installed environment. The command from the detached research checkout was:

```sh
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v test_research_volatility_integration test_research_trend_integration test_research_shape_integration test_research_outcomes test_research_integration test_candle_features test_candle_patterns test_trend_features test_volatility_features test_regime_features test_multiframe_features test_level_features test_external_context_features
```

**105/105 passed in 5.115 seconds**, with zero failures, errors or skips. With warnings forced to `always`, prior modules logged 13,900 occurrences of NumPy’s generic-timedelta deprecation, including 13,893 in the existing multiframe helper. The proposed suite, independent checks and benchmark logged no warnings.

Each benchmark case used one full-wrapper call in a fresh process. `perf_counter_ns()` timed the build after imports and fixture preparation. Linux `getrusage(RUSAGE_SELF).ru_maxrss / 1024` measured the process high-water mark, including inputs and returned objects. The fixture used integer OHLC, P1 lookback 4, trend periods `(2,4,2,3,2,2)`, volatility parameters `(3,2,4,2)` and context disabled. Normal bars released one second after close with a two-second cutoff. The delayed case shifted ordinal 2 modulo 17 by three native steps. The missing case removed that ordinal.

| Opportunities / cadence | Pattern | Suffix slots per family | Ready rows | Wall time (ms) | Peak RSS (MiB) |
|---|---|---:|---:|---:|---:|
| 75 / 5m | Complete | 2,850 | 71 | 461.76 | 70.7 |
| 75 / 5m | Delayed | 2,295 | 58 | 394.03 | 69.6 |
| 75 / 5m | Missing | 557 | 48 | 326.26 | 68.0 |
| 375 / 1m | Complete | 70,500 | 371 | 5,584.13 | 70.7 |
| 375 / 1m | Delayed | 58,521 | 307 | 4,778.14 | 71.3 |
| 375 / 1m | Missing | 2,979 | 263 | 1,356.10 | 70.4 |

The wrapper reuses the trend family’s version tuples, then reselects and validates those bars for volatility. It rebuilds exact ranges, ATR state, return energies and closing-price sums on each suffix. A dense D-row window replays D(D+1)/2 slots per family. Trend history retains that many ID references. Endpoint mode limits the output conversions, while rational arithmetic cost still depends on numerator and denominator size. The table reports single shared-runner observations of the whole stack. It establishes no production latency or capacity guarantee.

Approval covers only this synthetic integration and its shared-helper change. Full Mint acceptance, missing original warehouse and fee artifacts, source rights and admission, real-data training, economic evaluation and profitability remain separate pending or blocked gates.
