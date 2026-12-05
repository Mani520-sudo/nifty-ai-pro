# RESEARCH-008 revision 1 · Independent review

**CHANGES REQUIRED.** The prior-window extrema, distances, touch flags and close states agreed with an independent scan on the ordinary-range fixtures. One reproducible defect remains in the IST date reset. Near the upper pandas nanosecond limit, the helper can discard valid history within one date and reuse the previous date’s history across midnight. All 57 repository tests selected for this review passed. [Reviewed patch, issue #15](https://github.com/Mani520-sudo/nifty-ai-pro/issues/15)

## Required correction · Preserve the actual IST date across timestamp resolutions

At `level_features.py:60` and `:79`, the helper converts the timezone-aware timestamp column to IST and calls `.date()` on the iterated timestamps. On the pinned stack, a valid UTC nanosecond timestamp can have an IST wall time beyond the local nanosecond representation. Local date extraction then wraps to 1677-09-21. The error affects which prices enter the prior window.

This reproducer uses three closes spanning IST midnight, constant OHLC and a one-bar lookback. Both runs represent the same instants.

```python
import pandas as pd
from level_features import levels

for unit in ("s", "ns"):
    t = pd.date_range("2262-04-11 18:29", periods=3, freq="min",
                      tz="UTC", unit=unit)
    frame = pd.DataFrame({"timestamp": t, "open": 2, "high": 3,
                          "low": 1, "close": 2})
    out = levels(frame, minutes=1, lookback=1)
    print(unit, out.prior_support.notna().tolist())
```

The local closes are 23:59, 00:00 and 00:01. The seconds run correctly returns `[False, False, True]`. The nanoseconds run returns `[False, True, True]`, emitting support 1 and resistance 3 on a row that should still be in warmup.

| Native cadence | First of three UTC closes on 2262-04-11 | Expected rows with a ready level | Observed at ns resolution |
|---|---|---|---|
| 1 min | 18:16 | missing, ready, ready | missing, ready, missing |
| 1 min | 18:29 | missing, missing, ready | missing, ready, ready |
| 5 min | 18:10 | missing, ready, ready | missing, ready, missing |
| 5 min | 18:25 | missing, missing, ready | missing, ready, ready |

I derived the expected dates with Python UTC datetimes and `zoneinfo.ZoneInfo("Asia/Kolkata")`. Across UTC, Kolkata and New York input representations, all 12 ns cases disagreed and all 36 s/ms/µs cases agreed. At 18:16 UTC, local-date extraction at ns precision returned April 11, April 11 and September 21, 1677. At 18:29 it returned that same 1677 date three times. These fixtures test the helper’s documented timezone-aware input contract. They make no claim about an exchange session in 2262.

Derive the IST date from an overflow-safe representation while retaining original precision for native-step comparisons. In the two one-minute reproducers, using a separate UTC seconds-resolution series solely for local-date extraction returned the correct civil dates. Add regression tests for both reset errors at both cadences, resolution invariance and a step off by one nanosecond. The latter must still reset history. The proposed patch was left unedited.

## Revision and scope

Fetched the current CTS assignment and the public issue body updated at `2026-12-05T15:52:45Z`. Verified the detached base with `git rev-parse HEAD` and the dependency blobs with `git ls-tree HEAD`.

| Object | Verified ID |
|---|---|
| Base | `3b8c2f3e5aa6bca2ae64e040b2d550c8b6787a97` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| trend_features.py | `25eece4643918df19182c8c35277b412cb6fdde9` |
| warehouse_plan.py | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` |

Extracted the single fenced UTF-8 diff and retained its final LF. The decoded body contained zero CR characters, so CRLF-to-LF normalization left the bytes intact. The diff was **10,933 bytes** with SHA-256 `b6230fc1b4bdfa681262315516f189d85e7bf1b91510f44be535ca85d46d6364`. Both `git apply --check ../issue.diff` and `git apply ../issue.diff` succeeded. After testing, the reverse applicability check passed, `git diff --exit-code HEAD` was clean, and status showed only the additions `level_features.py` and `tests/test_level_features.py`. Only the new test imports the module. The active model schema, existing feature modules, risk and admission code have no changes.

## Independent reconstruction and causality

The disposable oracle used direct positional slices for the preceding L lows and highs. It inspected every adjacent elapsed step and IST date in the candidate window using UTC integer ticks and Python civil dates. It used exact rational prices to calculate support S, resistance R, the signed distances C/S − 1 and 1 − C/R, and channel position (C − S)/(R − S). It checked float64 output against exact rounding midpoints, including ties and the sign of zero. It checked both inclusive touch comparisons, all six close states, and the missing-value mask independently.

Across **9,214 row evaluations**, all 73,712 cells matched on the ordinary-range fixtures: 26,615 finite numeric values, 15,978 present flags or labels and 31,119 missing cells. The 48 extreme-date cases above were evaluated separately.

- **Extrema and expiry.** At both cadences, tested increasing, decreasing, alternating, tied and seeded random paths at lookbacks 1, 2, 5, 16, 30, 95, 96 and 97, including windows equal to or longer than the path. A directed fixture forced duplicate highs and lows to expire at different rows. The scan and queues agreed when the older tie expired and when the last tie left the window.
- **Touch and close semantics.** All four flag combinations and all six states occurred. A candle entirely above or below a level did not touch it. A wick spanning the prior range touched both levels. Exact endpoints were inclusive. With a flat prior range, channel position was missing and the close could be below, above or at both levels. For a current candle initially spanning prior levels 8 and 12, changing its OHLC to a flat 20 preserved those levels, changed both touches from true to false and changed the signed distance.
- **Numeric extremes.** Subnormal inputs exercised a one-subnormal nonzero width. A much wider channel with a close just below or above support produced correctly signed negative or positive zero after final underflow. Maximum finite and adjacent floats, large-integer halfway rounding, distance overflow and channel-position overflow were exercised. A mixed nullable/NumPy fixture had exact prior endpoints 2⁵³ and 2⁵³+1 that displayed identically. A close at the upper endpoint produced `at_resistance` and position 1. The exact width remained positive.
- **Cadence, index and future prices.** Ordinary IST-midnight, missing-native-bar, split-session and one-nanosecond off-step resets matched the oracle at both cadences. UTC, New York and Sydney representations agreed at s/ms/µs/ns precision on ordinary dates. All **90 prefix comparisons**, **90 valid future-suffix price perturbations** and **88 current-candle changes** passed on gapped paths. Current-candle changes preserved the two prior levels at that row. Outputs retained positional alignment with repeated MultiIndex labels, and input deep copies remained equal after evaluation.
- **Validation.** Empty frames preserved all eight columns, index and dtypes (five float64, two nullable boolean, one Python-backed nullable string). A lookback of 10⁴⁰⁰ kept every output in warmup. Covered nullable integers/floats, signed and unsigned NumPy integers, float16/32/64, invalid bounds, nonpositive or missing prices, unsupported dtypes, missing/duplicate columns, invalid timestamps and malformed parameters. The harness observed 58 expected ValueError rejections. Appending a row with invalid OHLC rejected an entire frame whose valid prefix succeeded. Valid-prefix causality does not imply partial output on invalid batches.

## Commands, environment and warnings

Ran on Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. For each filename below, the command was `python -B -W default -m unittest discover -s tests -p '<filename>' -v`.

| Filename | Passed |
|---|---:|
| test_level_features.py | 6 |
| test_candle_features.py | 8 |
| test_candle_patterns.py | 4 |
| test_trend_features.py | 10 |
| test_volatility_features.py | 12 |
| test_regime_features.py | 8 |
| test_multiframe_features.py | 9 |

The six level tests emitted no warnings. Existing generic-timedelta deprecation warnings appeared in `test_candle_features.py` line 103, `test_volatility_features.py` lines 75 and 77, `multiframe_features.py` lines 80, 106, 133 and 156, and `test_multiframe_features.py` lines 123 and 156. Independent scripts ran with `PYTHONPATH=review python -B -W default` followed by `independent.py`, `boundary.py` or `bench.py`.

## Synthetic benchmark

Timed the whole function on seeded integer walks with varying opens and wicks (seeds 1510 onward). Each full day had 75 five-minute or 375 one-minute rows. Three-session cases used April 8–10, 2024. Gapped cases removed positions 40, 111, 182 and so on within each day. Each configuration had one warmup and five timed calls, with garbage collection before timing. Memory is peak traced allocation during a separate call, excluding prebuilt input. Each cell lists **median milliseconds / peak KiB**.

| Cadence | Sessions | Coverage | Observed rows | L=1 | L=5 | L=30 |
|---|---:|---|---:|---:|---:|---:|
| 5 min | 1 | Complete | 75 | 2.57 / 66.1 | 2.48 / 65.1 | 2.40 / 63.2 |
| 5 min | 1 | Gapped | 74 | 2.66 / 65.6 | 2.49 / 64.9 | 2.11 / 60.0 |
| 5 min | 3 | Complete | 225 | 4.99 / 149.1 | 4.88 / 147.8 | 4.41 / 140.1 |
| 5 min | 3 | Gapped | 222 | 4.88 / 147.2 | 4.82 / 144.7 | 3.82 / 128.1 |
| 1 min | 1 | Complete | 375 | 7.25 / 242.6 | 7.39 / 242.5 | 7.31 / 240.4 |
| 1 min | 1 | Gapped | 370 | 7.22 / 239.3 | 7.15 / 236.9 | 7.07 / 220.6 |
| 1 min | 3 | Complete | 1,125 | 20.96 / 711.8 | 21.27 / 710.9 | 20.89 / 704.2 |
| 1 min | 3 | Gapped | 1,110 | 19.77 / 701.8 | 20.77 / 693.9 | 16.03 / 642.7 |

Each index enters each deque once and is removed at most once. Extrema maintenance takes amortized O(N) deque operations, with O(min(N, L+1)) entries per deque. The full function also stores validated prices and row-aligned outputs in O(N) entries. Exact arithmetic and comparisons depend on operand bit lengths. Gaps can increase the number of warmup rows and reduce arithmetic work. These are synthetic measurements on one runtime.

The review covered public source and synthetic inputs only. The broader repository suite, actual point-in-time availability, exchange admission, instrument lineage and predictive performance were outside scope. Full Mint acceptance remains separate.
