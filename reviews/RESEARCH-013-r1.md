# RESEARCH-013 revision 1 — Synthetic candle-shape integration

**APPROVE** for the opt-in synthetic shape extension. All **6 proposed and 85 previously reviewed test methods passed**. An independent calculation matched all **20,520 shape cells across 4,104 decisions**. Every P1 feature and decision-metadata field matched the standalone P1 result on those runs. No defect requiring a P3 correction was found.

The distinction that matters for use of this output held at both cadences. A released flat candle has five false flags. A missing candle, or one released even one nanosecond after its original decision cutoff, has five missing flags. A current candle can have a shape while its prior levels are still unavailable.

## Reviewed patch

I fetched the assignment at `7f2c13adc286d1e8729b5b04c711feeb273fc0fb` and issue 20, updated 2026-12-05 17:01:32 UTC. I extracted its sole fenced UTF-8 diff, normalized CRLF to LF and retained the final LF. The patch measured **9,060 bytes**, SHA-256 **`6909c54b591a6b1b4644ce5b32ff47f66c2aefe1a3c1f19c0662771ea6b7d0db`**. Both `git apply --check` and unmodified `git apply` succeeded in a fresh detached checkout. [Issue 20](https://github.com/Mani520-sudo/nifty-ai-pro/issues/20) · [Approved P2 review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/19c9599d1b1b5d0ddaa5b12d8b9bdab796807c22/reviews/RESEARCH-012-r1.md)

| Verified object | Git object ID |
|---|---|
| Research base commit | `187840dd9a9f6f4867fc9ff048c87d7b8a254ea4` |
| research_integration.py | `7f54e3dd2f306118ccb07fbee4df9b74033234f3` |
| tests/test_research_integration.py | `fb5b368407652b1428252db2303696f0b4852fc1` |
| candle_patterns.py | `06727d2ddcc46ef3514d3adff20030f8bda1e6c2` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| Added research_shape_integration.py | `5742016bee2e25294c369d5876b12fe49d2f39b1` |
| Added tests/test_research_shape_integration.py | `c9351f0f59fef3fb8ee0153f895e73e5995e226e` |

These were the only two added paths. The tracked diff against the base was empty after execution. Existing code had no reference to the new wrapper. The original P1, P2, baseline CLI, warehouse admission and risk paths retained their base blobs. P2’s module matched `cb5ccbaac17c80e060dcc56d94e3c99fa4bf17de`.

## Independent calculation

For each decision I selected the raw candle with that exact native close and a release at or before the decision cutoff. The oracle used time and release directly, independently of P1's version selection. It did not call the geometry or shape helpers. For a released nonflat candle it computed each ratio from exact rational representations of the four input prices, then rounded each ratio to binary64 before applying the inequalities.

| Output | Independent rule for a released, nonflat candle |
|---|---|
| `shape_eligible` | True whenever high exceeds low |
| `doji_like` | Absolute body fraction ≤ doji maximum |
| `long_lower_wick` | Body ≤ wick body maximum, lower wick ≥ dominant minimum, upper wick ≤ opposite maximum |
| `long_upper_wick` | Body ≤ wick body maximum, upper wick ≥ dominant minimum, lower wick ≤ opposite maximum |
| `marubozu_like` | Body ≥ marubozu minimum |

Body was `abs(close-open)/(high-low)`, lower wick was `(min(open,close)-low)/(high-low)`, and upper wick was `(high-max(open,close))/(high-low)`. All five fields had nullable boolean dtype. The four descriptors may overlap.

The 32 full-grid builds crossed four registered windows, two cadences, complete or impaired availability, and optional context off or on. The windows were 2024-04-09 09:15–15:30, both 2024-03-02 split windows (09:15–10:00 and 11:30–12:30), and the 2025-02-01 validation Saturday 09:15–15:30, all in IST. Their scheduled counts at 1m/5m were 375/75, 45/9, 60/12 and 375/75. These were generated fixtures.

The RNG seed was `4183 + 31*window_index + 2*native_minutes + impaired`, with windows indexed from zero in that order. Prices used adjacent signed and unsigned integer ticks at and above 2⁵³. Randomized candle widths were 0, 3, 8, 16, 20, 31 or 64 ticks. The impaired variant dropped every eleventh slot starting at ordinal 3 and included releases before, at and after the two-second cutoff. Input timestamps used seconds, milliseconds, microseconds and nanoseconds with Asia/Tokyo, Europe/Paris, America/New_York and UTC displays.

| Observed result | Decisions |
|---|---:|
| Visible nonflat | 2,698 |
| Visible flat | 434 |
| Unavailable | 972 |
| Doji-like true | 1,106 |
| Long lower wick true | 226 |
| Long upper wick true | 190 |
| Marubozu-like true | 264 |

The first three counts partition the 4,104 rows. The flag counts use the explicit test parameters `(.25, .25, .625, .125, .75)` in constructor order. They are fixture evidence only.

## Boundary and contract checks

- **Rounding and equality.** Candles with body 2/8, dominant wick 5/8 and opposite wick 1/8 triggered the corresponding long-wick rule at all three equalities. Mirroring the candle triggered the other wick rule. Moving individual thresholds one representable float across each boundary changed the affected flags. Body 6/8 triggered the inclusive marubozu threshold. A body of exactly 1/3 passed a doji maximum of `float(1/3)`, which lies below the exact rational, and failed at the immediately smaller float. This discriminates between comparing rounded geometry and comparing exact ratios directly.
- **Represented prices.** Additional cases covered nullable UInt64 near its maximum, adjacent large ticks, float16, nullable Float32 and Float64, ordinary float64, minimum positive subnormals and the largest finite float64. A nonflat candle with a subnormal body difference over an extreme range remained eligible when its body fraction rounded to zero. The resulting flags matched the oracle. The supplemental oracle checked 101 rows over 22 builds, including typed empty and unavailable-only cases.
- **Parameters.** Each field requires an ordinary Python int or float in [0, 1]. The constraints `doji_max_body <= wick_max_body < marubozu_min_body` and `wick_max_opposite < wick_min_dominant` held. I observed **294 expected ValueErrors** across populated, all-unavailable and typed-empty input shapes: 270 type/range cases, 15 inconsistent orderings and 9 wrong outer specs. Cases included booleans, NumPy scalars and arrays, missing and masked values, decimal and rational objects, NaN/infinities and out-of-range neighbors. Valid 0 and 1 integer endpoints returned ordinary Python floats in the separate canonical `ShapeSpec`. No parameter was fitted or supplied by default.
- **Schema and provenance.** The complete P1 column sequence was preserved and the five `shapes__` columns appeared last, giving 18 columns without context and 21 with it. The independent checks compared every base cell and metadata cell with pandas exact frame equality. They verified `synthetic-candidate-frame-shapes-v1`, the P1 helper-version tuple followed by `single-candle-shapes-v1`, spec, lineage, context spec, scheduled count and original index. No threshold, version ID, timestamp, outcome or decision ID was a predictor column. Stable decision IDs keyed both tables despite repeated source MultiIndex labels and repeated original decision labels. Inputs retained their values, dtypes and indexes. For populated and empty outputs, renaming either output index preserved the other table's key and the original input labels. Populated feature and metadata index arrays had separate storage.
- **External context.** Exact parity with P1 held for shuffled revisions, enabled-empty streams and signed negative zero. In targeted cases at both cadences, a revised context value appeared at release equality and stayed hidden when released one nanosecond after cutoff. It became visible by the next decision even when that decision’s candle was absent. All five shape flags remained missing there, independent of context readiness.

## Causality and outcome separation

I checked every cut of six additional paths of up to ten decisions across the regular window and both split windows at 1m and 5m. For each of **65 cuts** I compared the entire feature and decision-metadata prefix four ways: using only versions released by cutoff, appending full inputs with shuffled context, changing still-future prices/IDs/releases and context, and adding a previously absent slot with a post-cutoff release plus a later context revision. All **260 paired frame comparisons** passed exactly.

In six further cases, a version released one nanosecond after its own decision matched an absent version at that decision. Its later release could restore history for P1 levels, while the original shape stayed missing. Release at equality produced available shape flags. Invalid OHLC in the future suffix rejected the whole batch in all six probes, consistent with P1 input validation.

I also ran P2 before and after the shape wrapper on identical inputs and compared its label table exactly. Across six alternative immutable fixtures, changing a later candle from a full-body rise to a flat candle at a lower price flipped the earlier P2 target from 1 to 0 and changed the later candle’s own flags. The earlier decision’s entire X row and metadata stayed identical. This isolates the shape computation from the subsequent outcome.

## Test execution and benchmark

Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. All 11 installed locked package versions matched the base. From the detached checkout with the pinned interpreter selected, the commands were:

```sh
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v test_research_shape_integration
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v test_research_outcomes test_research_integration test_candle_features test_candle_patterns test_trend_features test_volatility_features test_regime_features test_multiframe_features test_level_features test_external_context_features
```

| Suite | Passed | Failures / errors / skips | Elapsed |
|---|---:|---:|---:|
| Proposed shape integration | 6 | 0 / 0 / 0 | 0.466 s |
| Prior P2, P1 and eight helper suites | 85 | 0 / 0 / 0 | 2.580 s |

The proposed suite emitted zero warnings. With warnings forced to `always`, the prior suite logged 13,900 occurrences of NumPy's generic-timedelta deprecation, including 13,893 in the existing multiframe helper. The independent checks and benchmark emitted no warnings.

Each benchmark cell gives **median build time in milliseconds / peak process RSS in MiB**. I used a fresh process per case, one warmup and three timed full-wrapper calls with `perf_counter_ns()`. Linux `getrusage(RUSAGE_SELF).ru_maxrss / 1024` included imports, fixture storage and returned frames. Measurement used a shared cloud machine without CPU pinning.

| Decisions / cadence | Availability | Visible candles | Without context, ms / MiB | With context, ms / MiB |
|---|---|---:|---:|---:|
| 75 / 5m | Complete | 75 | 179.19 / 71.3 | 164.08 / 70.4 |
| 75 / 5m | Missing and delayed | 66 | 123.52 / 69.7 | 114.49 / 71.2 |
| 375 / 1m | Complete | 375 | 754.17 / 71.5 | 782.49 / 72.0 |
| 375 / 1m | Missing and delayed | 337 | 616.65 / 71.6 | 640.51 / 70.1 |

The benchmark used integer OHLC, lookback 4, decisions two seconds after close and ordinary releases one second after close. Impaired runs delayed ordinals equal to 1 modulo 17 by two native steps and removed ordinals equal to 4 modulo 23. Optional context supplied one observation every fifth decision with an eight-step age limit.

Beyond P1, the wrapper maps B version IDs, scans D decisions, and recomputes geometry in a batch for V visible candles. It deep-copies the D-by-F base matrix and allocates five D-length nullable columns. The additional work is O(B+D+V+D×F) under ordinary dictionary lookup and fixed-width inputs. P1’s repeated complete lookback-window checks still contribute O(D×L) dense price-path work. Missing history can skip those computations. The figures measure the full adapter and do not establish incremental shape-only or production latency.

## Approval boundary

These descriptive single-candle flags carry no implied trend, trading recommendation or validated threshold choice. The interface relies on declared synthetic lineage and a single immutable version per native close. Full Mint acceptance, original warehouse/fee artifacts, source rights and admission, training, economic evaluation and profitability remain separate pending or blocked gates. The review used public code and generated fixtures only.
