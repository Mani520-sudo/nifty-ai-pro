# RESEARCH-012 revision 1 — Synthetic direction outcomes

**APPROVE** for the separate, opt-in synthetic P2 outcome module. I found no P2 defect requiring correction. All **8 proposed and 77 previously reviewed tests passed**. An independent oracle matched **451,269 output cells across 34,713 decisions** and exercised all six states for each supported cadence/horizon combination. In nine controlled cases the later label changed from up to down while the original P1 feature row and decision metadata stayed exactly equal.

This approval covers close-to-close direction in one declared synthetic window. An origin close is an index measurement. It supplies no executable fill, option return, cost estimate or profitability evidence.

## Artifacts and isolation

The review inbox was `f87c9f84aec370f3072cb337be34960d5ab9fb1e`. I fetched issue 19, updated 2026-12-05 16:52:56 UTC, extracted its single fenced UTF-8 diff, normalized CRLF to LF and retained the final LF. The result was **16,585 bytes**, SHA-256 **`0cb84421ca1f8e56c9cb17831792a3e19e0a00fec01c0a9efc6177d1ca3ed07f`**. Both `git apply --check` and unmodified `git apply` succeeded in a fresh detached checkout. [Proposed patch](https://github.com/Mani520-sudo/nifty-ai-pro/issues/19) · [Approved P1 review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/5c481f3ab28c244c4e6e31975837af3fea0ab7e2/reviews/RESEARCH-011-r2.md)

| Verified object | Git object ID |
|---|---|
| Research base commit | `42dd0e45666e68752adc06e78939424f53c7728e` |
| research_integration.py | `7f54e3dd2f306118ccb07fbee4df9b74033234f3` |
| tests/test_research_integration.py | `fb5b368407652b1428252db2303696f0b4852fc1` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| external_context_features.py | `89d5d0827cc9c471ecf23c1e3a38778beedfd5c0` |
| warehouse_plan.py | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` |
| Added research_outcomes.py | `cb5ccbaac17c80e060dcc56d94e3c99fa4bf17de` |
| Added tests/test_research_outcomes.py | `ad928266699b260a76be303a8081ce65cf7274cb` |

The outcome module and its test file were the only additions. After execution the diff of tracked files against the base was empty. No existing code referenced the new module. The active CLI, P1, warehouse, admission and risk paths retained their base versions. The review used public source and generated inputs in memory.

## Oracle and state precedence

I reconstructed each opportunity grid from explicit local clocks at UTC+05:30. Native closes ran from one step after opening through the inclusive final close. The expected target was the origin close plus the elapsed horizon. The first and second 2024-03-02 split windows had independent origins and ends.

| Synthetic date and partition | Window in IST | Full opportunities at 1m / 5m |
|---|---|---:|
| 2024-04-09 development | 09:15–15:30 | 375 / 75 |
| 2024-03-02 development | 09:15–10:00 | 45 / 9 |
| 2024-03-02 development | 11:30–12:30 | 60 / 12 |
| 2025-02-01 validation | 09:15–15:30 | 375 / 75 |

For each window and native cadence, I generated complete, delayed, and delayed-plus-missing paths. The deterministic RNG seed was `7081 + 43*window_index + 7*native_minutes + pattern_index` in table order, indexed from zero. Prices included adjacent UInt64 values above 2⁵³ with mixed signed/unsigned OHLC columns. Release delays were chosen from zero, one second, two seconds, two seconds plus one nanosecond, and one, two or twenty native steps. The gapped variant also dropped rows with probability 0.13. Each supported horizon ran with a full window, an interior deadline, and a partial decision prefix evaluated at its last cutoff.

The expected-row calculation used the independently generated grid, a lookup of the supplied origin release, and a snapshot of versions visible by evaluation. It applied the following tests in order. The first failed condition set the state.

| Required condition | State on failure |
|---|---|
| The planned endpoint has a native slot inside this window. | `outside_window` |
| Its time is at or before the explicit deadline. | `after_deadline` |
| The origin version was released by the **original decision cutoff**. | `origin_unavailable` |
| Evaluation has reached the planned endpoint. | `target_not_reached` |
| Every scheduled version from origin through target is visible by evaluation. | `outcome_unavailable` |
| All conditions pass. | `ready` |

For ready rows I compared exact represented endpoint prices using Python rational arithmetic, rounded the return once, and derived movement and target from the exact price comparison. I independently constructed the chronological tuple of version IDs and took the maximum release over the entire path. The expected calculation called no project calendar, selection or arithmetic helper. The comparison included all 13 columns on every row, including planned endpoints and missing payloads on ineligible rows.

| Native / horizon (min) | Outside window | After deadline | Origin unavailable | Target not reached | Outcome unavailable | Ready |
|---|---:|---:|---:|---:|---:|---:|
| 1 / 1 | 24 | 1,275 | 1,509 | 7 | 131 | 3,039 |
| 1 / 5 | 120 | 1,275 | 1,477 | 39 | 391 | 2,683 |
| 1 / 10 | 240 | 1,275 | 1,430 | 84 | 538 | 2,418 |
| 1 / 15 | 360 | 1,275 | 1,384 | 123 | 591 | 2,252 |
| 1 / 30 | 720 | 1,254 | 1,271 | 199 | 605 | 1,936 |
| 5 / 5 | 24 | 249 | 305 | 6 | 30 | 583 |
| 5 / 10 | 48 | 249 | 294 | 13 | 52 | 541 |
| 5 / 15 | 72 | 249 | 283 | 20 | 62 | 511 |
| 5 / 30 | 144 | 246 | 260 | 32 | 98 | 417 |

All 324 builds matched. On every row, origin close ≤ decision cutoff < planned endpoint. All nine payload fields were missing unless ready. For ready rows, the tuple included every native slot in order, including both endpoints. A delayed intermediate could determine `outcome_available_at` even when the target version had already arrived. Missing or unreleased dependencies produced the same as-of state.

## Boundary, arithmetic and isolation checks

- **Exact timing.** For all nine cadence/horizon pairs I tested the endpoint at deadline equality and a deadline one nanosecond earlier, and evaluated immediately before and at the endpoint. Across 25 origin, target and intervening-slot probes I separately withheld or removed the same version. Releasing the origin at its decision cutoff passed. A release one nanosecond late permanently disqualified that origin for that decision. A delayed target or intermediate became eligible exactly at its later release. Releases after the endpoint deadline could support a later evaluation when the endpoint itself met the deadline. Tests also covered decision cutoff at one nanosecond before the next native close, rejection at that close, evaluation equal to decision cutoff, and rejection when evaluation preceded a supplied decision. The final split-window slots stayed outside even when a later registered window existed.
- **Fixed evaluation and P1 isolation.** I checked all 13 cuts of 12-decision paths for each of nine cadence/horizon combinations. At one fixed evaluation time I removed unreleased input, perturbed still-future prices, IDs and releases, and added a previously absent or future slot with a post-evaluation release. All **351 exact label-frame comparisons** passed. In a separate paired test at each combination, later target versions produced opposite exact movements and binary labels in alternative immutable fixtures. The labels agreed while neither target was visible. Rebuilding P1 yielded identical X and decision metadata at the original cutoff in both alternatives. Label columns stayed separate from X. Editing a returned target or renaming its index left P1 and a fresh outcome calculation intact.
- **Numeric limits.** Tested UInt64 near its maximum, adjacent Int64 values at 2⁵³, nullable Float32/Float64, float16, positive subnormal prices and adjacent large float64 prices. At origin `2**64-1` and target `2**64-2`, the displayed endpoint prices were equal but movement was −1, target 0 and the return matched the rounded exact fraction `-1/(2**64-1)`. Flat rows had movement 0 and a valid non-up target. The path from the smallest positive float64 to the largest raised the specified overflow error. Reversing it produced a finite return rounded to −1. The path through one and two minimum subnormals gave returns +1, −0.5 and 0 for up, down and flat.
- **Subnormal-return reachability.** A nonzero close-to-close relative return cannot itself be subnormal with these permitted positive prices in a single close-column dtype. For integers, one tick divided by the maximum UInt64 is already about 5.42×10⁻²⁰. Two distinct representable binary64 prices near one another differ by at least about 2⁻⁵³ of the origin. Subnormal prices have wider relative spacing. To test output conversion separately I passed exact rational values ±2⁻¹⁰⁷⁴ and −2⁻¹⁰⁷⁶ to `finite_float`. It preserved both minimum subnormals and emitted negative zero for the last case. Signed underflow was observed at the conversion helper only.
- **Schema, IDs and provenance.** Checked UTC nanosecond origin, cutoff, planned end and latest release, float64 prices and return, nullable Int8 movement and target, Python-backed string state and endpoint IDs, and an object column containing immutable dependency tuples on ready rows. Seconds, milliseconds, microseconds and nanoseconds were rotated across all four input timestamp columns and both scalar time parameters, using UTC, Asia/Kolkata, Europe/Paris and America/New_York. Unique decision IDs retained order even with repeated input labels. Typed empty bars, empty decisions, named repeated Index and MultiIndex labels, and CategoricalIndex labels retained their declared schema and original labels. Scheduled count, spec, outcome spec, lineage and schema version matched. Input frames compared equal before and after the oracle runs.
- **Validation.** An independent adversarial run recorded **112 expected ValueErrors** across outcome parameters (34), lineage (28), feature spec (4), calendar (11), bar schema/values/IDs (18), decision schema/IDs/cutoffs (13), split mixing (2), finite output overflow (1) and invalid future input (1). Cases included masked and array scope values, non-Python integer horizons, forbidden horizon/cadence pairs, invalid clocks, duplicate versions or decisions, extra target columns, out-of-grid bars, noncontiguous decisions, unknown windows and wrong partitions. Date-only probes covered embargo edges, development probes, sealed and CAS regimes, holiday/weekend and dates outside the reviewed calendar. Whole-batch validation rejected an invalid price after an otherwise valid evaluation prefix. No sealed observations were read.

During the independent append probe, concatenating a UTC appended release with a Europe/Paris release column produced an object dtype. The adapter correctly rejected the malformed fixture. I constructed the appended timestamp in the column’s declared zone and reran the full causal harness successfully. The proposed patch was applied unchanged throughout.

## Executed tests and warnings

Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. All 11 installed dependency versions matched the base’s `requirements.lock`. Commands ran from the detached research checkout with this interpreter selected.

```sh
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v test_research_outcomes
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v test_research_integration test_candle_features test_candle_patterns test_trend_features test_volatility_features test_regime_features test_multiframe_features test_level_features test_external_context_features
```

| Suite | Passed | Failures / errors / skips | Elapsed |
|---|---:|---:|---:|
| Proposed P2 methods | 8 | 0 / 0 / 0 | 0.216 s |
| Prior P1 and eight helper suites | 77 | 0 / 0 / 0 | 2.622 s |

The proposed tests cover separation and provenance, window/deadline, missing or late dependencies, evaluation cutoff, exact direction, future input isolation, datetime resolutions and strict/empty schemas. The prior suite comprises 10 P1 and 67 helper methods. The proposed suite emitted zero warnings. With warnings forced to `always`, the prior suite emitted 13,900 occurrences of the existing NumPy generic-timedelta deprecation, including 13,893 from the multiframe helper. The successful independent runs and benchmark logged no warnings.

## Synthetic benchmark

Each cell gives **median elapsed milliseconds / peak process RSS in MiB / ready labels**. Each of the 18 cells used a fresh process with one warmup and five timed calls. Times bracketed the adapter call with `perf_counter_ns()`. Linux `getrusage(RUSAGE_SELF).ru_maxrss / 1024` measured the process high-water mark, including imports, inputs and returned objects. These are single-machine synthetic measurements under shared scheduling.

| Scheduled decisions | Horizon (min) | Complete | Delayed releases | Delayed plus missing |
|---:|---:|---:|---:|---:|
| 75 at 5m | 5 | 3.286 / 70.4 / 74 | 3.681 / 69.0 / 66 | 2.965 / 69.3 / 58 |
| 75 at 5m | 15 | 4.203 / 69.5 / 72 | 3.300 / 70.1 / 58 | 3.405 / 70.5 / 44 |
| 75 at 5m | 30 | 3.457 / 70.1 / 69 | 3.823 / 70.3 / 48 | 3.566 / 70.7 / 28 |
| 375 at 1m | 5 | 8.003 / 70.0 / 370 | 7.016 / 68.6 / 272 | 6.557 / 70.5 / 176 |
| 375 at 1m | 15 | 7.838 / 69.3 / 360 | 7.020 / 70.6 / 112 | 5.985 / 70.8 / 7 |
| 375 at 1m | 30 | 9.071 / 70.2 / 345 | 7.007 / 69.2 / 0 | 6.667 / 69.4 / 0 |

The deadline was the final close, with evaluation two seconds later. Normal releases occurred one second after each close. The delayed case moved release ordinals equal to 4 modulo 23 to one nanosecond after evaluation. The last pattern additionally removed ordinals equal to 7 modulo 17. With one-minute bars and a 30-minute horizon, recurring delays interrupted every complete path.

For G scheduled slots, B input bars, D decisions and K native steps per horizon, grid construction, validation, close conversion and lookup setup cost O(G+B+D). Scanning paths and emitting ordered IDs cost up to O(D×(K+1)) additional work. Ready rows retain K+1 dependency references each. The timing and RSS figures establish neither production latency nor an allocation budget.

## Remaining gates

One call declares one fixture, source, instrument, fold, partition and registered window. P2 enforces the schedule and expects an immutable version per close. It cannot authenticate the caller’s fold membership, real historical vintages, source rights or custody. Outcome readiness does not grant feature eligibility. Full Mint acceptance, missing warehouse and frozen fee artifacts, real-data admission, fitting, calibration, economic evaluation and profitability remain separate pending or blocked gates. The review exercised no live, broker, acquisition, recorder or model-fitting path.
