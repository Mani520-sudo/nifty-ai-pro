# RESEARCH-008 revision 2 · Independent review

**APPROVE** the exact revision 2 patch for experimental prior-range descriptors. It fixes both errors from revision 1: losing valid history on the same IST date and carrying history across IST midnight near the upper nanosecond limit. All 48 original boundary cases passed, as did all 59 targeted repository tests. The independent price reconstruction found no discrepancy. [Issue #15](https://github.com/Mani520-sudo/nifty-ai-pro/issues/15) · [Revision 1 review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/eb3aa6299eb7c88644cd7d81d773064049917c9e/reviews/RESEARCH-008-r1.md)

## Reviewed artifact

I fetched the current CTS assignment and the public issue body updated at `2026-12-05T15:58:19Z`. I extracted the single complete fenced diff, excluding the fences and retaining its final LF. The decoded body contained zero CR characters, so CRLF-to-LF normalization left the bytes intact.

| Verified object | Value |
|---|---|
| Detached base | `3b8c2f3e5aa6bca2ae64e040b2d550c8b6787a97` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| trend_features.py | `25eece4643918df19182c8c35277b412cb6fdde9` |
| warehouse_plan.py | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` |
| Revision 2 diff | 13,723 bytes, SHA-256 `c035c7b52446a7482a5bb36afb4a51f2ee7b0935a0ec77c1cce4e0254128fbbc` |
| Revision 1 comparison diff | SHA-256 `b6230fc1b4bdfa681262315516f189d85e7bf1b91510f44be535ca85d46d6364` |

In a disposable checkout, `git rev-parse HEAD` and `git ls-tree HEAD` verified the base and blobs. Both `git apply --check ../issue.diff` and `git apply ../issue.diff` succeeded unedited. After testing, `git apply --reverse --check ../issue.diff` passed, `git diff --exit-code HEAD` was clean and `git status --short` showed only the additions `level_features.py` and `tests/test_level_features.py`. Only the new test imports the module. Existing feature modules, the active model schema, risk and admission code have no changes.

Comparing the applied files with revision 1 showed that date extraction now floors UTC ticks to whole seconds before conversion to an IST civil date. Cadence uses the difference of the original ticks as Python integers. UTC and IST civil dates must both fit Python years 1–9999, a documented input bound. The queues, price calculations, touch tests, labels and output schema are unchanged. The test file retains six original methods and adds two date/cadence regressions.

## Verification of the date fix

Each original fixture has three exact native closes and a one-bar lookback. The table shows which rows returned prior levels. I crossed each fixture with seconds, milliseconds, microseconds and nanoseconds, using UTC, Kolkata and New York input representations. The independent check used explicit expected masks and varying prices to verify the actual prior high and low on each ready row.

| Cadence | First UTC close on 2262-04-11 | Expected and observed | Cases passed |
|---|---|---|---:|
| 1 min | 18:16 | missing, ready, ready | 12/12 |
| 1 min | 18:29 | missing, missing, ready | 12/12 |
| 5 min | 18:10 | missing, ready, ready | 12/12 |
| 5 min | 18:25 | missing, missing, ready | 12/12 |

The independent timestamp harness passed **462 cases**, including those 48. It constructed timestamp columns directly from integer UTC ticks at their chosen resolution. The other 414 cases covered the following.

| Probe | Cases | Result |
|---|---:|---|
| Earliest valid ns tick and gaps spanning almost the entire signed ns range | 12 | Contiguous bars retained history at the lower bound. A long gap restarted warmup and the next native step recovered. |
| Native step longer or shorter by 1 ns | 36 | Both cadences reset exactly once and recovered on the next exact step at the lower bound, before 1970 and near the upper limit. |
| Pre-epoch midnight minus one native subsecond tick | 18 | At ms/µs/ns resolution the bar remained on the old local date and the next bar triggered the reset. |
| Historical midnight and offset transitions | 240 | Resets matched explicit civil-date expectations, including historical offsets with seconds, the 1905 jump over midnight, wartime summer time and the 1945 backward clock change within one date. |
| Civil endpoints and long gaps at coarse resolution | 18 | Contiguous pairs at the beginning of UTC year 1 and at the end of IST year 9999 worked. The intervening gap reset history. |
| Outside the supported UTC or IST civil range | 90 | The helper raised the documented ValueError, including a UTC instant still in year 9999 whose IST representation would be in year 10000. |

The date probes use the pinned IST ZoneInfo and the runtime’s timezone database. They establish software behavior at synthetic instants. Exchange hours and actual data availability are caller responsibilities.

## Independent price and causality checks

I reran the independent direct-scan oracle against revision 2. It inspected every elapsed step and local date in each candidate window, then took the minimum low and maximum high from the preceding L rows. It derived signed distances, channel position, touches and close state from exact rational prices. For each finite numeric result it checked the emitted binary64 value against the exact midpoints to adjacent floats, including ties and the sign of zero.

All **73,712 cells across 9,214 row evaluations** matched: 26,615 finite numeric values, 15,978 present flags or labels, and 31,119 missing cells. The timestamp matrix above was a separate run.

- **Extrema and expiry.** Tested increasing, decreasing, alternating, repeated-extrema and seeded random paths at both cadences with lookbacks 1, 2, 5, 16, 30, 95, 96 and 97. Duplicate highs and lows expired correctly when the older tie left the window and again when the last tie left.
- **Price semantics.** All six close states and four touch combinations occurred. A price gap entirely across a level gave no touch, a wick spanning both levels gave two touches, and equality at either endpoint counted. A flat channel yielded a missing position with known flags and state. A one-subnormal channel retained its nonzero width. Mixed nullable and NumPy columns distinguished prior endpoints 2⁵³ and 2⁵³+1 despite identical displayed float64 levels. A close at the latter gave position 1 and `at_resistance`. Maximum finite and adjacent floats, signed underflow, halfway rounding, and rejection of distance and channel-position overflow also passed.
- **Prior-only history.** All 90 prefix comparisons, 90 future-suffix perturbations and 88 current-candle changes passed at the two cadences on gapped paths. Replacing a current candle spanning levels 8 and 12 with a flat candle at 20 kept those two prior levels, changed both touches from true to false and changed its signed distance.
- **Input contract.** Split sessions, nonnative steps and local-midnight resets matched the scan. Repeated MultiIndex labels retained positional alignment and inputs matched deep copies. Empty results retained five float64, two nullable boolean and one Python-backed nullable string columns. A lookback of 10⁴⁰⁰ kept the frame in warmup. The price/parameter harness observed 58 expected ValueError rejections for invalid OHLC, schema, timestamps, parameters and output overflow. Appending an invalid OHLC row rejected the entire call although its valid prefix succeeded. Causality comparisons used valid complete inputs.

## Test execution and warnings

Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. For each filename below I ran `python -B -W default -m unittest discover -s tests -p '<filename>' -v` from the patched checkout.

| Filename | Passed |
|---|---:|
| test_level_features.py | 8 |
| test_candle_features.py | 8 |
| test_candle_patterns.py | 4 |
| test_trend_features.py | 10 |
| test_volatility_features.py | 12 |
| test_regime_features.py | 8 |
| test_multiframe_features.py | 9 |

The eight level tests emitted no warnings. Existing NumPy generic-timedelta deprecations appeared at `test_candle_features.py:103`, `test_volatility_features.py:75,77`, `multiframe_features.py:80,106,133,156` and `test_multiframe_features.py:123,156`. The independent executions used `PYTHONPATH=review python -B -W default` with `independent.py`, `date_edges.py` and `bench.py`.

## Synthetic timing and memory

Timed the whole public function on seeded integer walks with varying opens and wicks (seeds 1510 onward). Each regular day supplied 75 five-minute or 375 one-minute rows. Three-session inputs covered April 8–10, 2024. Gapped fixtures removed zero-based positions 40, 111, 182 and so on in each day. Each configuration used one warmup and five timed calls with garbage collection before timing. A separate tracemalloc call measured peak allocations excluding prepared input. Cells give **median milliseconds / peak KiB**.

| Cadence | Sessions | Coverage | Rows | L=1 | L=5 | L=30 |
|---|---:|---|---:|---:|---:|---:|
| 5 min | 1 | Complete | 75 | 2.53 / 69.4 | 2.38 / 68.3 | 2.28 / 65.8 |
| 5 min | 1 | Gapped | 74 | 2.35 / 68.9 | 2.26 / 68.2 | 2.13 / 62.5 |
| 5 min | 3 | Complete | 225 | 4.49 / 163.7 | 4.62 / 162.4 | 4.14 / 154.0 |
| 5 min | 3 | Gapped | 222 | 4.38 / 161.4 | 4.52 / 159.2 | 3.39 / 141.8 |
| 1 min | 1 | Complete | 375 | 6.38 / 259.1 | 6.94 / 258.8 | 6.69 / 256.1 |
| 1 min | 1 | Gapped | 370 | 6.92 / 255.9 | 7.08 / 253.6 | 5.83 / 236.5 |
| 1 min | 3 | Complete | 1,125 | 16.68 / 735.7 | 17.53 / 734.7 | 16.74 / 727.4 |
| 1 min | 3 | Gapped | 1,110 | 16.25 / 725.7 | 16.27 / 718.0 | 14.09 / 665.9 |

For N rows and lookback L, date preparation is linear and each index enters and leaves each deque at most once. Extrema maintenance takes amortized O(N) deque operations and O(min(N, L+1)) entries per deque. The complete call stores O(N) tick, date, price and output entries. Exact rational operation costs depend on operand size. These measurements describe this synthetic runtime only.

The review covered public source and synthetic inputs. The broader repository suite, source-version availability, single-instrument lineage, exchange admission and predictive performance were outside scope. Full Mint acceptance remains separate.
