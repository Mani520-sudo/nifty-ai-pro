# RESEARCH-014 revision 1 — Synthetic point-in-time trend integration

**CHANGES REQUIRED.** A late candle can make replay reject an otherwise valid decision. The wrapper converts all intermediate indicators to float64, including a historical rate of change (ROC) that was unavailable at its original decision. An overflow in that unused value prevents the wrapper from returning the current row, even when all eight current indicators are finite. I reproduced this at both 1m and 5m.

All **6 proposed and 91 previously reviewed test methods passed**. On the ordinary and impaired paths that returned successfully, an independent exact-arithmetic oracle matched all **15,744 trend cells across 1,968 decisions**, including warmup masks, history states and ordered dependency IDs. The finding below concerns which decisions the wrapper can return.

## Finding and revision 2 acceptance

At `research_trend_integration.py:99–100`, the wrapper calls `trend` for the entire visible suffix and then takes the last row. The pinned helper converts every row of every indicator to float64 at `trend_features.py:85` as it materializes that table. Reconstructing the recursive state requires historical arithmetic. Converting a past ROC to an output value is unnecessary for every other indicator and for the current ROC.

The reproduction uses the patch’s synthetic fixture, with the research root and `tests` on `PYTHONPATH`:

```python
import numpy as np
from test_research_integration import fixture
from test_research_trend_integration import TrendSpec, run

bars, decisions, spec, lineage = fixture(minutes=1, n=3, lookback=5)
for col in ("open", "high", "low", "close"):
    bars[col] = [np.nextafter(0.0, 1.0), 1.0, 1.0]
bars.loc[0, "available_at"] = decisions.cutoff.iat[2]
periods = TrendSpec(1, 2, 1, 1, 1, 1)

first_two = run(bars, decisions.iloc[:2], spec, lineage, periods)
assert first_two.history.trend_state.tolist() == ["current_unavailable", "warmup"]
run(bars, decisions, spec, lineage, periods)
# ValueError: indicator outside finite float64 range
```

All three prices are positive and exactly representable. The lookback keeps the unrelated P1 levels in warmup. At the second decision, only the second candle forms its visible suffix. When the delayed first candle is released at the third cutoff, the suffix becomes `('b0', 'b1', 'b2')`. The independent oracle gives:

| Third-decision field | Expected binary64 output |
|---|---:|
| Fast EMA | 1.0 |
| Slow EMA | 0.8333333333333334 |
| MACD | 0.16666666666666666 |
| MACD signal | 0.16666666666666666 |
| MACD histogram | 0.0 |
| Wilder RSI | 50.0 |
| ROC | 0.0 |
| Efficiency ratio | 0.0 |

The expected state is `ready`. The transient overflow is the retrospective second candle’s one-step ROC, `2**1074 - 1`. That value was never eligible for emission at the second decision. Moving the late release one nanosecond beyond the third cutoff returns a valid shorter suffix. Delaying the **second** candle instead reproduced the same exception and the same finite final outputs. Both late-candle variants failed at both cadences, for four confirmed false rejections. As a control, releasing the first two candles on time correctly raised the same exception at the second decision, where the overflowing ROC really was requested.

**Narrow correction.** Share the helper’s exact calculations with an endpoint-only emission path. Preserve exact recursive state across the full visible suffix and convert only the eight requested endpoint values to float64. Keep the standalone helper’s full-table behavior, whole-batch input-domain checks and genuine endpoint-overflow rejection. Add regression coverage for the four delayed-release cases and the true-overflow controls. Recheck dependency tuples and prefix invariance after the change. The issue is a false rejection on newly visible history. No future-price value appeared in an earlier successful output.

## Verified artifacts

I fetched the review inbox at `e581837f5fd6ffc56c262c294e3d088103d982d9` and issue 21, updated 2026-12-05 17:09:58 UTC. Its sole fenced UTF-8 diff measured **12,668 bytes** after CRLF-to-LF normalization with the final LF retained. SHA-256 was **`acae18097df92facd93818f72c943a6ae3cdad524e870c1c9abf8ee89eae6a9a`**. Both `git apply --check` and unmodified `git apply` succeeded in a fresh detached checkout. [Issue 21](https://github.com/Mani520-sudo/nifty-ai-pro/issues/21) · [Approved shape review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/a0f33ac374301430dc87e39c9f38761ccbdc9ae2/reviews/RESEARCH-013-r1.md)

| Verified object | Git object ID |
|---|---|
| Research base commit | `068a8324d327573f5bd8f8e736f3e4d9d93d31c4` |
| research_shape_integration.py | `5742016bee2e25294c369d5876b12fe49d2f39b1` |
| tests/test_research_shape_integration.py | `c9351f0f59fef3fb8ee0153f895e73e5995e226e` |
| research_integration.py | `7f54e3dd2f306118ccb07fbee4df9b74033234f3` |
| tests/test_research_integration.py | `fb5b368407652b1428252db2303696f0b4852fc1` |
| trend_features.py | `25eece4643918df19182c8c35277b412cb6fdde9` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| external_context_features.py | `89d5d0827cc9c471ecf23c1e3a38778beedfd5c0` |
| Added research_trend_integration.py | `1c776e1bcb71b42d6ffad5e9c6a770b8ee4e4db4` |
| Added tests/test_research_trend_integration.py | `3dea9483bdbb90d09fd9728c0d789356c895756b` |

The last two paths were the only additions. After execution, the diff of tracked files against the research base was empty. Existing source did not reference the new wrapper. The P1, P2, shape, baseline, warehouse and risk paths retained their base blobs.

## Independent suffix and indicator reconstruction

At each decision the oracle generated native slots from the fixture’s registered opening, scanned forward to the current close, and discarded the accumulated suffix at each absent or still-unreleased slot. A current version released by cutoff equality belonged to the suffix. The expected provenance was the ordered tuple of IDs in the remaining suffix, or None if the current candle was unavailable. The expected calculations called no production trend, smoothing or suffix-selection helper.

For each suffix the oracle used exact rational representations of the closes. Fast and slow EMAs started with the arithmetic mean of their first period and then used weight `2/(period+1)`. MACD subtracted the slow EMA from the aligned fast EMA. The signal EMA seeded from available MACD values, and the histogram used the exact MACD-minus-signal difference. For RSI, the first period of signed changes seeded mean gains and losses, followed by Wilder smoothing with weight `1/period`. Zero gain and zero loss gave 50. ROC used the current close divided by the lagged close, minus one. Efficiency used absolute net change divided by the sum of absolute changes over its own period, with zero for a flat path. Only the expected endpoint was rounded. Each comparison included the individual NaN mask and sign bit of each finite output.

The 24 builds crossed 1m and 5m, three availability patterns, and four registered windows. I used the full ordinary 2024-04-09 session, both full 2024-03-02 split windows (09:15–10:00 and 11:30–12:30 IST), and up to 40 decisions from the 2025-02-01 validation session. Generated closes took seeded up, down or flat integer steps. The seed was `803 + 37*window_index + 3*native_minutes + pattern_index` in that order. The first pattern released at cutoff equality, the second added delays including one nanosecond and multiple native steps, and the third also dropped ordinal 3 modulo 13. The period sets in constructor order were `(2,5,3,4,3,2)`, `(1,3,1,2,1,4)` and `(3,7,4,1,5,3)`. Context varied across calls.

| State or cell count | Independent matches |
|---|---:|
| Ready decisions | 780 |
| Warmup decisions, with per-field masks | 503 |
| Current unavailable, eight NaNs and no dependency tuple | 685 |
| Finite trend values | 7,237 |
| Masked trend values | 8,507 |

Every successful full-grid and prefix comparison retained the preceding shape adapter’s X columns, decision metadata, ordered IDs, scheduled count and original labels. The extended schemas had 26 or 29 columns, ending in eight float64 indicators. The new schema ID was `synthetic-candidate-frame-trend-v1`, and the previous helper tuple gained `contiguous-close-trend-v1`. The separate history table had Python-backed string state and object-typed dependency tuples. The explicit integer trend periods and canonical float shape parameters were preserved outside X. No outcome, decision ID or dependency field appeared among the predictors.

## Adversarial and causal checks

- **Numeric and parameter boundaries.** An additional 26 successful oracle calls checked 156 rows, including flat, subnormal and adjacent maximum-float closes, float16, exactly representable UInt64 values beyond 2⁵³, and periods as large as 10²⁰⁰. The flat ready row gave equal EMAs, zero MACD/signal/histogram, RSI 50, zero ROC and zero efficiency. A high of `2**53+1` with an exactly representable close was accepted. A lossy close in the last supplied row was rejected even with empty or earlier decision prefixes, as required by whole-batch domain validation. Separate negative probes observed 240 period-scalar, 20 outer-spec/order, six lossy-close and two genuine endpoint-overflow rejections. Booleans, NumPy integers, floats, arrays and nonpositive periods failed the strict integer contract.
- **Input and output identity.** Typed empty inputs, all-unavailable prefixes, repeated original decision labels, and repeated source MultiIndex labels were exercised. The mixed-resolution fixtures used seconds, milliseconds, microseconds and nanoseconds with Asia/Tokyo, Europe/Paris, America/New_York and UTC displays. Comparing inputs before and after the calls found no mutation. On populated and empty outputs, independently renaming X, decision metadata or history preserved the other tables’ `decision_id` keys and the input labels. Populated output indexes had independent backing storage.
- **Future changes.** On six bounded ordinary and split-window paths, all 65 cuts were compared four ways: visible releases only, full inputs with a prefix of decisions, changes to still-future prices/IDs/releases and external context, and insertion of a previously absent slot plus a later context revision. All **260 comparisons** preserved X, decision metadata **and history** exactly. Six additional scenarios showed that a historical release at cutoff equality restored the full ordered chain. Releasing it one nanosecond later preserved the absent-bar result at that decision and restored history at the following decision. The unavailable current row never received a stale trend.
- **Context and P2.** In six explicit context revisions, the original negative zero persisted through the cutoff, and the revised value appeared at the following decision. Trend columns and the history table were identical across the two context versions. In six alternative immutable price fixtures, a later close flipped the earlier P2 target from up to down and changed the later EMA. The earlier X, decision metadata and history all stayed equal. Computing the trend wrapper on identical inputs also preserved the separate P2 label table.

## Test execution and benchmarks

Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. All 11 installed dependency versions matched the base’s `requirements.lock`. The commands below ran from the detached checkout with that interpreter selected.

```sh
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v test_research_trend_integration
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v test_research_shape_integration test_research_outcomes test_research_integration test_candle_features test_candle_patterns test_trend_features test_volatility_features test_regime_features test_multiframe_features test_level_features test_external_context_features
```

| Suite | Passed | Failures / errors / skips | Elapsed |
|---|---:|---:|---:|
| Proposed trend integration | 6 | 0 / 0 / 0 | 0.820 s |
| Prior shape, P2, P1 and helper suites | 91 | 0 / 0 / 0 | 3.320 s |

The proposed suite emitted zero warnings. The prior suite logged 13,900 occurrences of NumPy's generic-timedelta deprecation under the forced `always` filter, including 13,893 in the existing multiframe helper. The independent probes and benchmark logged no warnings. The four unexpected replay rejections were observed outside the proposed suite.

The benchmark ran each case once in a fresh process, with imports and fixture construction before the `perf_counter_ns()` timer. It measured the full adapter with lookback 4, trend periods `(2,4,2,3,2,2)`, and context disabled. Normal integer bars released one second after close with cutoffs two seconds after close. The delayed pattern moved ordinal 2 modulo 17 three native steps later. The missing pattern removed that ordinal instead. Linux `getrusage(RUSAGE_SELF).ru_maxrss / 1024` includes interpreter, inputs, temporaries and retained output. The shared runner had no CPU pinning.

| Decisions / cadence | Inputs | Total suffix slots replayed | Ready rows | Wall time (ms) | Peak RSS (MiB) |
|---|---|---:|---:|---:|---:|
| 75 / 5m | Complete | 2,850 | 71 | 333.46 | 71.5 |
| 75 / 5m | Delayed | 2,295 | 58 | 265.76 | 71.5 |
| 75 / 5m | Missing | 557 | 48 | 205.43 | 72.0 |
| 375 / 1m | Complete | 70,500 | 371 | 3,455.63 | 72.1 |
| 375 / 1m | Delayed | 58,521 | 307 | 3,048.12 | 70.5 |
| 375 / 1m | Missing | 2,979 | 263 | 1,122.44 | 71.7 |

A complete D-decision window replays D(D+1)/2 native slots and retains that many version-ID references across its history tuples. Missing slots bound later suffixes. Delayed releases can restore a long suffix, so earlier short suffixes cannot be reused blindly. Exact rational numerator and denominator sizes affect arithmetic cost in addition to the quadratic count of slots. These measurements characterize the synthetic workloads only.

## Scope of the verdict

Re-review the endpoint-overflow correction before accepting this synthetic trend extension. Full Mint acceptance, original warehouse and frozen fee artifacts, real source admission, model fitting, economic evaluation and profitability remain separate pending or blocked gates. The review used public source and generated fixtures only.
