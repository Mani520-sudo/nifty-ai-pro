# RESEARCH-007 revision 2 · Independent review

**APPROVE** the exact revision 2 patch for experimental aggregation and directional agreement. It fixes the revision 1 defect that rejected representable UTC decision cutoffs near the nanosecond limit. All 51 targeted tests passed. Independent checks also reproduced the four reported boundary cases, verified constituent eligibility and OHLC aggregation at both native cadences, and found no outstanding correction. Full Mint acceptance and empirical predictive usefulness remain separate. [Issue #14](https://github.com/Mani520-sudo/nifty-ai-pro/issues/14) · [Revision 1 verdict](https://github.com/Mani520-sudo/nifty-ai-pro/blob/306b2eba1238dfbd7bc19a0f39e60355b1dbc664/reviews/RESEARCH-007-r1.md)

## Exact revision

I fetched the current CTS assignment and issue body from GitHub. The reviewed issue body was updated at `2026-12-05T15:47:20Z`. The single fenced diff was extracted from the decoded body as UTF-8, retaining its final LF and excluding the fences. Its body contained zero CR characters, so CRLF normalization changed no bytes.

| Object | Verified value |
|---|---|
| Detached base | `980d0e7673df51566096db4e4c5a9990ba556db8` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| trend_features.py | `25eece4643918df19182c8c35277b412cb6fdde9` |
| warehouse_plan.py | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` |
| Revision 2 diff | 18,656 bytes, SHA-256 `3caa1f1d16ef2c2f9aa22b15a6113e2ebc76f4d89a5b08a9e2c5f03fb378acc0` |
| Archived revision 1 diff | 17,120 bytes, SHA-256 `a74cc6e6d2622e3b12e104b7a159295f96bf537538e56b00c7a13528c1212cc3` |

Verified the Git objects with `git rev-parse HEAD` and `git ls-tree HEAD` in a disposable checkout. Both `git apply --check ../issue.diff` and `git apply ../issue.diff` succeeded unedited. The reverse applicability check passed after testing. `git diff --exit-code HEAD` was clean and `git status --short` showed exactly two additions, `multiframe_features.py` and `tests/test_multiframe_features.py`. Earlier features, the active model schema, admission and risk code are unchanged.

Comparing the applied files to revision 1 showed three related implementation edits. The timestamp helper accepts a target zone, availability uses UTC, and the decision calculation converts the close to UTC nanoseconds before adding the delay. Session origins and emitted bar closes still use IST. The test file adds one boundary regression method and retains the previous eight methods. No other implementation or test changes appeared.

## Absolute cutoff and source availability

I used the original one-row case, a 100-price bar closing on 2024-04-09 at 03:46:00 UTC (09:16 IST). A separate harness computed the cutoff with Python integer epoch arithmetic. It constructed timezone-aware columns directly from integer ticks at each selected resolution. The oracle thus avoided pandas local-time addition and avoided narrowing coarse availability to nanoseconds.

| Delay (s) | Exact UTC cutoff on 2262-04-11 | Observed result |
|---:|---|---|
| 7,510,717,876 | 18:17:16 | Early or exactly-on-time releases returned 100. A release one ns later yielded a missing bar. |
| 7,510,717,877 | 18:17:17 | The first formerly rejected second passed the same three checks. |
| 7,510,737,676 | 23:47:16 | The last representable whole-second cutoff passed the same three checks. |
| 7,510,737,677 | 23:47:17 | Exceeds the UTC nanosecond maximum. The call raised the expected cutoff ValueError, including with an early release. |

The matrix crossed four close resolutions with four availability resolutions (s, ms, µs, ns) and three close/source timezone pairs (IST/UTC, UTC/IST, New York/Auckland). Late inputs used one native tick beyond the cutoff, including one ns at ns resolution. For each of the first three delays, 96 early/equal cases admitted the bar and 48 late cases left all 29 fields missing. For actual cutoff overflow, all 120 constructible cases raised. These **552 cases** passed. A further nine cases supplied year-2500 availability at s/ms/µs precision across the timezone pairs. All correctly yielded missing bars at the last representable whole-second cutoff. Every admitted case retained its 2024 bar-close timestamp at 09:16 IST.

## Aggregation, agreement and causality

I reran the independent revision 1 reconstruction against revision 2. It grouped native observations by their ordinal slot from a specified window open, checked every expected close in each group, and used the latest constituent availability as the release time. It derived OHLC from the first open, maximum high, minimum low and final close. For returns it required both endpoints and all intervening complete bins, computed an exact rational close ratio, and compared the final binary64 value. All 89,407 cells across 3,083 evaluated rows matched, including 44,688 numeric observations, 16,612 timestamps or labels and 28,107 missing values.

- **Resolution and release.** Verified 1/5/15/30-minute targets from one-minute rows and 5/15/30-minute targets from five-minute rows. Every unsupported one-minute field remained missing. Missing and out-of-order late constituents suppressed the latest scheduled bin. Exact cutoff equality released that bin. A one-nanosecond delay deferred it until the next eligible decision. A two-day decision delay never admitted a later-closing bar. A missing intervening bin suppressed the return while preserving the latest complete OHLC.
- **Session geometry.** The last complete regular 30-minute bar ended at 15:15 IST, including at the 15:30 native close. Each of the 09:15 and 11:30 split-session openings on 2024-03-02, the evening opening on 2024-11-01 and the afternoon opening on 2025-10-21 anchored its own bins. Warmup restarted across the break and across dates, including for versions released in later sessions. The helper rejected off-grid, subsecond and out-of-window closes, registered closures, an outside-register date and the unresolved CAS regime. A direct comparison against revision 1 also matched every output at both cadences and lookbacks 1 and 5 on gapped, delayed split and regular sessions (478 one-minute rows and 94 five-minute rows per lookback).
- **Values and directions.** Both cadences produced all_up, all_down, all_flat, mixed, conflict and missing agreement as independently expected. Mixed nullable UInt64/Int64/Float32/Float64 OHLC columns retained the distinction between closes 2⁵³ and 2⁵³+1. The direction was up and the return was 2⁻⁵³ despite identical displayed closes. Exact high/low validation rejected an invalid bound hidden by float rounding. Minimum subnormals, maximum finite and adjacent floats, binary64 halfway cases and overflowing returns were exercised.
- **Input contract.** The harness observed 44 expected rejections across missing, invalid or unsupported prices, invalid timestamps, malformed periods/delays, duration or cutoff overflow, and invalid calendar/grid inputs. A lookback of 10⁴⁰⁰ preserved eligible OHLC and held all trends in warmup. Empty and populated frames retained their positional index, including repeated MultiIndex labels, and all 29 columns had the expected float64, nullable Python string or IST nanosecond datetime dtype. Input deep copies compared equal after evaluation.
- **Future independence and batch behavior.** All 87 prefix comparisons and 87 perturbed-suffix comparisons passed at the two native cadences with missing bars and delayed availability. The suffix changes affected both prices and version release times. In separate two-row probes, the first row alone succeeded, while appending an invalid OHLC row or a row whose decision exceeded the UTC limit raised for the entire batch. Valid-prefix value invariance and whole-input validation therefore have distinct consequences for callers.

## Tests and warnings

Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. For each filename below, I ran `python -B -W default -m unittest discover -s tests -p '<filename>' -v` against the detached patch.

| Filename | Passed |
|---|---:|
| test_multiframe_features.py | 9 |
| test_candle_features.py | 8 |
| test_candle_patterns.py | 4 |
| test_trend_features.py | 10 |
| test_volatility_features.py | 12 |
| test_regime_features.py | 8 |

The suite emitted NumPy generic-timedelta deprecation warnings from `multiframe_features.py` lines 80, 106, 133 and 156, and `tests/test_multiframe_features.py` lines 123 and 156. Existing warnings appeared in the candle geometry test at line 103 and the volatility tests at lines 75 and 77. The warnings flag future compatibility on this stack. The disposable checks ran as `PYTHONPATH=review python -B -W ignore::DeprecationWarning <script>` for `independent.py`, `boundary.py` and `bench.py`.

## Synthetic benchmark

The benchmark generated varying integer OHLC from seeds 1400 onward for regular sessions starting at 09:15 IST. Each complete day contained 375 one-minute or 75 five-minute rows. The three-session cases used April 8–10, 2024, removed zero-based positions 19 modulo 47 each day, and delayed positions 7 modulo 23 by two native steps plus 60 seconds. Every configuration used a 60-second decision delay. Each row reports three whole-function timings after one warmup, with garbage collection before timing. Peak traced allocations came from a separate tracemalloc call and exclude input preparation.

| Native minutes | Sessions | Input rows | Lookback | Median ms | Range ms | Peak KiB |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 375 | 1 | 262.3 | 249.6–270.7 | 950 |
| 1 | 1 | 375 | 5 | 486.8 | 483.9–487.3 | 944 |
| 1 | 3 | 1,101 | 1 | 456.1 | 451.0–485.9 | 2,323 |
| 1 | 3 | 1,101 | 5 | 602.6 | 556.5–651.4 | 2,301 |
| 5 | 1 | 75 | 1 | 19.2 | 18.5–19.3 | 221 |
| 5 | 1 | 75 | 5 | 32.9 | 32.9–33.6 | 221 |
| 5 | 3 | 219 | 1 | 44.8 | 44.7–45.1 | 512 |
| 5 | 3 | 219 | 5 | 70.9 | 70.8–73.1 | 504 |

With N observed bars, G scheduled native slots, native cadence m, lookback L and supported widths w, grid construction and constituent visits take O(G + N(L+1) Σ(w/m)) in the fully warmed worst case. Missing bins can short-circuit history scans. Oversized lookbacks skip the scan during warmup. Storage includes the per-date grids, source rows, 29 output columns and a temporary list of at most max(w/m) constituents. These timings describe the synthetic runs on this machine.

The review used public source and synthetic inputs. The broader repository suite, independent certification of real exchange hours, source rights, instrument lineage, actual version availability and admission were outside this review. No empirical predictive evaluation was performed.
