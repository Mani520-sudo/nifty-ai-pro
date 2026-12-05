# RESEARCH-014 revision 2 — Synthetic point-in-time trend integration

**APPROVE** for the opt-in synthetic trend extension. The revision 1 replay-overflow finding is closed. All four original delayed-release cases now return the correct finite decision row. Genuine overflow at a requested endpoint still raises an error. The standalone helper retains its full-table behavior by default. The final regression run passed **8 proposed and 91 previously reviewed tests**, with zero failures, errors or skips.

## Resolution of the replay defect

The reproduction uses three positive, exactly representable closes: the smallest positive float64, then 1, then 1. The fast, slow, signal, RSI, ROC and efficiency periods are `(1, 2, 1, 1, 1, 1)`. When candle 0 or candle 1 is delayed until decision 2, a retrospective one-step ROC would be `2**1074 - 1`. That historical value was never eligible for emission. Revision 1 failed while converting it. Revision 2 keeps the exact historical state and converts only the requested endpoint.

| Independent check | Observed result |
|---|---|
| Delay candle 0 until decision 2, at 1m and 5m | First two states were `current_unavailable`, `warmup`. Decision 2 was ready with dependency IDs `('b0','b1','b2')`. |
| Delay candle 1 until decision 2, at 1m and 5m | First two states were `warmup`, `current_unavailable`. Decision 2 returned the same ready row and full dependency tuple. |
| Move each release one nanosecond past decision 2 | The suffix at decision 2 was `('b1','b2')` for delayed candle 0 and `('b2',)` for delayed candle 1. Per-field warmups matched the independent oracle. |
| Release both candles on time, requesting the overflowing second decision | The wrapper raised `ValueError` at both cadences. The standalone default, explicit False and explicit True calls also rejected an overflowing requested endpoint. |

For all four recovered endpoints, the eight emitted values in field order were `[1.0, 0.8333333333333334, 0.16666666666666666, 0.16666666666666666, 0.0, 50.0, 0.0, 0.0]`. The two-decision prefix exactly matched the corresponding rows in the longer build for X, decision metadata and trend history. [Revision 1 finding and reproduction](https://github.com/Mani520-sudo/nifty-ai-pro/blob/f820344835904abacd63a6a4820c46519fc9b3a7/reviews/RESEARCH-014-r1.md)

## Artifact identity and shared-helper compatibility

I fetched the review inbox at `96c1fc4a7f59279673d8c8f77964762a581dbee6`. Issue 21, updated 2026-12-05 17:16:01 UTC, supplied a single fenced UTF-8 diff. After CRLF-to-LF normalization with its final LF retained, it measured **18,720 bytes**, SHA-256 **`1d99840a3feab7113cfc1c0f9440baf8a9b6ef40aadac2c8d5c5c58393349f24`**. Both `git apply --check` and unmodified `git apply` succeeded in a fresh detached checkout. [Issue 21](https://github.com/Mani520-sudo/nifty-ai-pro/issues/21)

| Verified object | Git object ID |
|---|---|
| Research base | `068a8324d327573f5bd8f8e736f3e4d9d93d31c4` |
| research_shape_integration.py | `5742016bee2e25294c369d5876b12fe49d2f39b1` |
| tests/test_research_shape_integration.py | `c9351f0f59fef3fb8ee0153f895e73e5995e226e` |
| research_integration.py | `7f54e3dd2f306118ccb07fbee4df9b74033234f3` |
| tests/test_research_integration.py | `fb5b368407652b1428252db2303696f0b4852fc1` |
| trend_features.py, before | `25eece4643918df19182c8c35277b412cb6fdde9` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| external_context_features.py | `89d5d0827cc9c471ecf23c1e3a38778beedfd5c0` |
| trend_features.py, after | `633e5a83c1f19f1a145c96115be71637c3ea0047` |
| Added research_trend_integration.py | `1659c9c2fe4efaa005e43ade289a4b3c97d6e659` |
| Added tests/test_research_trend_integration.py | `b88346c89bdf7c62682e0c18edad86352053acb7` |

The only modified base file was `trend_features.py`. Its changes add the strict keyword mode, select the final contiguous segment for endpoint calls, slice each exact indicator array before float conversion, and return the corresponding final index slice. I found no change to formulas, recurrence weights, seed rules, warmups or the helper version. Compared directly with revision 1, the wrapper adds `endpoint_only=True` at its sole trend call. The test file adds two methods. The existing P1, P2, shape, baseline, warehouse and risk paths retained their base versions.

I loaded the base helper from the pinned Git object alongside the candidate. Across **150 standalone cases**, the candidate's omitted flag and explicit False each matched the pinned full table exactly. Explicit True matched the last row of that table, including index, dtypes, masks and finite-value signs. Cases covered both cadences, typed empty frames, singletons, repeated labels, gaps, multiple segments, a trailing singleton and an IST date change at native cadence. Four earlier-overflow cases across the two cadences verified that full-table output still fails when any requested historical row overflows, while endpoint mode returns the independently calculated finite last row. These included overflow in the final segment and in a previous segment.

The public helper rejected 28 non-bool mode inputs, including `np.bool_`, on empty and populated frames. Forty-two checks confirmed the same full-input validation errors as the base helper across all three call forms, including invalid prices or timestamps in an earlier segment. Six instrumented checks counted exactly eight output conversions for a nonempty endpoint call and zero for an empty one.

## Independent point-in-time and numerical checks

For each decision, the oracle built native slots from the registered opening, scanned forward to the current close, and reset its accumulated suffix at every missing or unreleased slot. It calculated each indicator from exact rational closes without calling the project’s trend or smoothing helpers. EMA used an arithmetic-mean seed followed by weight `2/(period+1)`. The signal EMA seeded from available MACDs. RSI seeded mean gains and losses and used Wilder’s `1/period` weight, with 50 on a flat path. ROC used the fractional change from its lagged close. Efficiency used absolute net change over total absolute change, with zero on a flat path. Only expected endpoint values were rounded.

Across **24 builds and 1,968 decisions**, all **15,744 trend cells** matched, including 7,237 finite values and 8,507 masked values. History states and ordered dependency IDs matched for all 780 ready, 503 warmup and 685 current-unavailable rows. The builds covered the ordinary 2024-04-09 session, both registered split windows on 2024-03-02, and up to 40 decisions from the 2025-02-01 validation session. At each cadence I exercised complete paths, randomly delayed releases, and delayed releases with missing slots. The synthetic price seed was `803 + 37*window_index + 3*native_minutes + pattern_index`, with windows in the order listed. The paths used three different period sets and optional context.

- **Schema and ownership.** Base shape X and decision metadata matched exactly. The 26/29-column schema added eight float64 trend fields. The schema ID was `synthetic-candidate-frame-trend-v1`, and the helper-version tuple appended `contiguous-close-trend-v1`. The canonical float shape spec, explicit integer trend spec, original labels, scheduled count and source declarations were preserved. History states and dependency tuples remained separate from X, as did decision IDs, periods and outcomes. Populated and empty results allowed independent renaming of the X, metadata and history indexes. Input frames retained their values, dtypes and repeated labels.
- **Numeric domain.** A separate 30 oracle builds covered 168 rows, including the repaired cases, flat and subnormal prices, adjacent large floats, float16, losslessly representable UInt64 closes above 2⁵³, typed empty inputs and periods up to 10²⁰⁰. Strict checks recorded 240 invalid period-scalar and 20 invalid outer-spec/ordering rejections. A nonrepresentable integer close in a future row was rejected even for an empty decision prefix, consistent with whole-batch validation. An exactly representable close with a nonrepresentable integer high was accepted. The stricter condition belongs to this family's close inputs.
- **Causality.** All **260 comparisons at 65 prefix cuts** preserved X, decision metadata and history across visible-only inputs, future appends, changed still-future prices/IDs/releases and shuffled or revised context. Adding a previously missing bar with a later release did not reveal its retrospective presence. Six recovery probes verified equality and one-nanosecond lateness: restored history entered at the first eligible decision. Mixed s/ms/us/ns clocks and time-zone displays yielded the expected suffixes. An unavailable current row kept eight NaNs and no dependency tuple.
- **Context and P2 isolation.** In six context-revision cases a ready negative zero persisted through the cutoff and the revision became visible later. The trend fields and their provenance stayed identical. In six alternative immutable fixtures, a later close flipped the separate P2 target and changed the later EMA. The earlier X, decision metadata and history remained exactly equal. Calling the trend wrapper preserved the P2 table on identical inputs.

## Final regression run and synthetic benchmark

The final candidate ran once through the full requested regression suite after the targeted reviews. Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5 were used. All 11 package versions in the base lock matched the installed environment. The command from the detached research root was:

```sh
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v test_research_trend_integration test_research_shape_integration test_research_outcomes test_research_integration test_candle_features test_candle_patterns test_trend_features test_volatility_features test_regime_features test_multiframe_features test_level_features test_external_context_features
```

All **99/99** passed in **4.169 seconds**. With warnings forced to `always`, the prior modules logged 13,900 occurrences of the existing NumPy generic-timedelta deprecation, including 13,893 from the multiframe helper. The proposed module, independent probes and benchmark logged no warnings.

Each benchmark case timed a single full-wrapper call in a fresh process after fixture setup, using `perf_counter_ns()`. Peak RSS is Linux `getrusage(RUSAGE_SELF).ru_maxrss / 1024` and includes the interpreter, imports, inputs and returned data. Context was disabled, shape/P1 lookback was 4 and trend periods were `(2,4,2,3,2,2)`. Bars ordinarily released one second after close, with a two-second decision cutoff. The delayed case shifted ordinal 2 modulo 17 by three native steps. The missing case removed that ordinal. Other review checks shared the cloud runner during part of measurement.

| Decisions / cadence | Inputs | Suffix slots replayed | Ready | Wall time (ms) | Peak RSS (MiB) |
|---|---|---:|---:|---:|---:|
| 75 / 5m | Complete | 2,850 | 71 | 333.74 | 70.3 |
| 75 / 5m | Delayed | 2,295 | 58 | 274.20 | 70.4 |
| 75 / 5m | Missing | 557 | 48 | 254.72 | 71.3 |
| 375 / 1m | Complete | 70,500 | 371 | 4,318.92 | 71.6 |
| 375 / 1m | Delayed | 58,521 | 307 | 3,204.59 | 71.7 |
| 375 / 1m | Missing | 2,979 | 263 | 1,179.79 | 70.6 |

Endpoint emission avoids converting unused rows. Exact history is still replayed for every decision. A dense D-decision window visits D(D+1)/2 suffix slots and retains that many version-ID references. Rational arithmetic cost also depends on intermediate numerator and denominator sizes. These measurements describe generated fixtures and provide no production throughput guarantee.

Approval covers only this synthetic extension and its reviewed helper change. Full Mint acceptance, original warehouse and frozen fee artifacts, source admission, training, economic evaluation and profitability remain separate pending or blocked gates.
