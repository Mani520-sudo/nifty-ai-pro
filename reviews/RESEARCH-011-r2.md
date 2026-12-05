# RESEARCH-011 revision 2 — Synthetic point-in-time feature adapter

**APPROVE** for the opt-in, in-memory synthetic P1 adapter. Both revision 1 findings are closed. All **10 proposed and 67 prior test methods passed** on the pinned runtime. The independent reconstruction matched all **44,118 feature and decision-metadata cells**. A separate side-by-side run found identical revision 1 and revision 2 outputs for every valid decision on the same 16 full-grid builds. No outstanding correction was found within P1.

## Disposition of the revision 1 findings

| Finding | Independent revision 2 evidence | Disposition |
|---|---|---|
| A missing or mutable scope declaration could survive validation and invalidate the returned provenance. | For each of `partition`, `normalization`, `release_basis` and `window_open`, I tested 20 invalid values against both a populated seven-decision fixture and its typed empty prefix. **160/160 raised ValueError**. The eight matching valid controls succeeded. | Closed |
| Renaming the feature index also renamed the decision metadata key. | I tested both rename directions with empty and populated outputs, three original index types, and context disabled, enabled-empty or populated. **36/36 cases passed**. On the untouched output, `reset_index()` retained the key name `decision_id` and its original ordered values. | Closed |

The original missing masked scalar and one-element mutable array cases were included for every field. Additional invalid values included a zero-dimensional array, a two-element array, a NumPy string scalar, NaN, pandas NA and NaT, None, containers, a Series, an Index, bytes, a Python string subclass, a boolean, empty and whitespace-suffixed strings, and an incorrect plain-string enum or clock. Plain Python strings accepted for the controls included `development`, `represented_numeric_no_rescale`, `synthetic_clock` and the registered second-window opening `11:30`. The full-grid run also accepted the correct validation partition. The adapter checks scalar type and spelling before enum or schedule comparisons.

For index isolation, original labels included a repeated named Index, a repeated named MultiIndex and a CategoricalIndex. Renaming either output left the input and returned original labels, names and types intact. The populated output index arrays had separate backing storage. Both empty outputs retained their key names through reset and their original typed labels.

## Patch identity and scope

I fetched the assignment at `b0393ba102eeee37409f3a1887c56c56fd1ea0c2`. Issue 18 contained one fenced UTF-8 diff, updated 2026-12-05 at 16:34:24 UTC. After normalizing CRLF to LF and retaining the final LF, the patch measured **24,724 bytes**, SHA-256 **`d88640ec0ab16147857492337394c852dc0efc0d862046c18a3908efac5a8a29`**. Both `git apply --check` and unmodified `git apply` succeeded in a fresh detached checkout of the verified base. [Issue 18](https://github.com/Mani520-sudo/nifty-ai-pro/issues/18) · [Revision 1 findings](https://github.com/Mani520-sudo/nifty-ai-pro/blob/b17f2d7bc5553a82f662692d166547657e8b4238/reviews/RESEARCH-011-r1.md)

| Verified object | Git object ID |
|---|---|
| Research base commit | `30a2e1b9d6c95339b6d071e7bceae05f81c0a945` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| level_features.py | `768cafc32b941ac426ebc6330446fef266473ed4` |
| external_context_features.py | `89d5d0827cc9c471ecf23c1e3a38778beedfd5c0` |
| warehouse_plan.py | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` |
| pilot_sessions.py | `e78cbfa2cb5aab34b0ae641ec7eca3d54e3d30cb` |
| Added research_integration.py | `7f54e3dd2f306118ccb07fbee4df9b74033234f3` |
| Added tests/test_research_integration.py | `fb5b368407652b1428252db2303696f0b4852fc1` |

I compared the applied files directly with the previously reviewed revision 1 blobs (`111998c3516c60f8f33b6378e3b69f5d2b45602a` and `b9b53f50396b01f5a0020ebaada217719403a834`). The implementation has two changed regions. In `grid_for`, the existing `require_text` guard now covers all four fields before comparison. The metadata DataFrame takes `index.copy(deep=True)`. The test file adds two methods and retains the original eight. After execution the only additions were those two proposed paths, and the diff of every tracked file against the research base was empty. The implementation, helpers and callers for the active model CLI, warehouse admission and risk controls retain their base versions. P2 outcomes, labels and target timestamps do not appear in either output.

## Independent point-in-time reconstruction

The review oracle built its schedule directly from the local opening and closing clocks and a fixed +05:30 offset. It started at the first native close, included the final close, and evaluated every slot at both cadences. Each row below ran once with context and once without.

| Generated session | Window (IST) | 1-minute / 5-minute decisions |
|---|---|---:|
| 2024-04-09, ordinary development | 09:15–15:30 | 375 / 75 |
| 2024-03-02, first exceptional window | 09:15–10:00 | 45 / 9 |
| 2024-03-02, second exceptional window | 11:30–12:30 | 60 / 12 |
| 2025-02-01, exceptional Saturday in validation | 09:15–15:30 | 375 / 75 |

At each decision the oracle rescanned supplied bars for closes at or before the decision’s bar and releases at or before its cutoff. It computed geometry from the selected current row and levels from the exact preceding native slots, using rational arithmetic on the represented prices until emitting a float. It computed nullable flags and close categories independently. A separate scan of context releases selected the latest eligible event, then its latest eligible revision, and applied the exact age limit. The expected values used neither the adapter’s calendar and selection functions nor its three feature helpers.

- **Parity and schema.** Across 2,052 decision rows, every value and missing mask matched for the 13 base features, three optional context features and seven metadata fields. Checks covered float64 outputs, nullable booleans, Python-backed strings, UTC nanosecond metadata, ordered unique decision keys, retained original labels and full scheduled counts for explicit prefixes. A second comparison against revision 1 matched both complete DataFrames, original labels, helper versions, schema version and scheduled count in all 16 valid builds.
- **Price releases.** Geometry required the current release. Levels also required every prior slot in the lookback, within the same window. An exact-cutoff release counted, while one nanosecond of lateness masked the affected block. Warmup, unavailable current bars and incomplete history produced their respective states. Delayed history recovered when available or when the missing slot left the lookback. The ledger retained absent slots without closing gaps. Numeric probes covered unsigned integers adjacent above 2⁵³, mixed nullable signed/unsigned and floating columns, flat prices, zero-width channels, subnormal prices and a correctly rejected float64 output overflow.
- **Optional context.** Tests exercised opening and closing event boundaries, rejected pre-roll and cross-window observations, shuffled rows, revisions with later releases, stale values, not-yet-released values and stable version IDs. Exact age 120 seconds was eligible and one nanosecond older was stale. A ready negative zero retained its sign. A ready context observation could coexist with an unavailable current price. A typed empty stream emitted three masked context features and state `not_yet_available`; disabling context yielded the 13-column schema and state `disabled`. The predictor columns contained no source positions, version IDs, state-of-availability fields or labels. Context readiness alone does not establish training eligibility.
- **Timestamp and schema boundaries.** Decisions, closes, context events and releases used seconds, milliseconds, microseconds and nanoseconds with different displayed time zones. Exact comparisons survived conversion. The additional edge harness recorded **78 expected ValueErrors**: 13 date, 6 spec, 8 lineage, 10 bar schema/identity/time, 8 decision schema/identity/time, 8 price, 12 context data, 7 context pairing/spec, 3 split-window, 1 overflow and 2 invalid-future cases. Checks included repeated closes and version IDs, noncontiguous decision prefixes, invalid cutoffs, wrong partitions, unknown windows, all five registered probe dates, embargo edges, holiday/weekend, sealed, CAS and out-of-range dates. Date probes used constructed calendar metadata only.
- **Causal metadata and input integrity.** On six additional bounded paths covering both cadences and the ordinary and two exceptional windows, I checked all 75 cuts, including empty and full prefixes. Four variants per cut retained only visible releases, appended full valid inputs, perturbed still-future prices/context/releases, or added a later revision and a previously absent bar released after the cutoff. All **300 paired comparisons** preserved both X and decision metadata exactly. A future release did not reveal whether a price was retrospectively absent or simply unreleased. Input bars, decisions and context retained their values, dtypes and indexes. Invalid future prices or context can still reject the entire batch during validation.

In a separate equality probe I initially set the cutoff 0.5 seconds after close while the generated current price was released at +1 second. The adapter correctly returned `current_unavailable`, invalidating my expected prior-history assertion. I moved the fixture cutoff to +1.5 seconds to isolate the prior release and reran both cadences at equality and one nanosecond late. All four cases agreed with the oracle, including a later decision with available context and unavailable price. This adjustment affected only the disposable review probe.

## Test execution

Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. All 11 installed package versions matched `requirements.lock`. From the detached checkout, with the pinned interpreter selected, I ran:

```sh
PYTHONWARNINGS=always PYTHONPATH=.:tests python -m unittest -v test_research_integration
PYTHONWARNINGS=always PYTHONPATH=.:tests python -m unittest -v test_candle_features test_candle_patterns test_trend_features test_volatility_features test_regime_features test_multiframe_features test_level_features test_external_context_features
```

| Suite | Passed | Failures / errors / skips | Suite elapsed |
|---|---:|---:|---:|
| Proposed adapter | 10 | 0 / 0 / 0 | 1.191 s |
| Prior geometry, patterns, trend, volatility, regime, multiframe, levels, context | 67 (8+4+10+12+8+9+8+8) | 0 / 0 / 0 | 2.630 s |

The proposed methods cover roles and dtypes, late/missing inputs, context provenance, prefix and input integrity, exact/flat prices, calendar barriers, scope declarations, independent indexes and empty inputs. The eight prior modules use generated examples. The volatility subprocess checks local decimal-context isolation. No estimator ran. With warnings forced to `always`, the proposed suite emitted zero warnings. The prior suite emitted 13,900 occurrences of the NumPy generic-timedelta deprecation, including 13,893 from the existing multiframe helper. The independent oracle and edge harness produced 6,776 and 59 occurrences respectively from their own time arithmetic. The supplementary probes and benchmark fixture setup also emitted this deprecation. No numerical mismatch accompanied it.

## Synthetic benchmark

Each cell gives **elapsed seconds / peak process RSS in MiB** for one adapter build in a fresh process. The full regular window had 75 five-minute or 375 one-minute decisions. Current releases were one second after close and cutoffs two seconds after close. In the impaired fixture, close ordinals equal to 7 modulo 53 were removed and releases equal to 4 modulo 37 were delayed two native steps. Enabled context supplied an observation every fifth decision with an eight-step age limit.

| Decisions | Lookback | Complete, context off | Complete, context on | Missing/late, context off | Missing/late, context on | Ready levels, complete / impaired |
|---:|---:|---:|---:|---:|---:|---:|
| 75 | 1 | 0.321 / 69.5 | 0.219 / 70.6 | 0.244 / 71.1 | 0.258 / 70.2 | 74 / 66 |
| 75 | 8 | 0.281 / 70.1 | 0.189 / 69.2 | 0.185 / 70.9 | 0.163 / 69.1 | 67 / 48 |
| 75 | 32 | 0.188 / 70.5 | 0.155 / 70.1 | 0.152 / 71.0 | 0.130 / 69.8 | 43 / 18 |
| 375 | 1 | 0.910 / 69.7 | 0.870 / 71.2 | 0.847 / 71.3 | 0.835 / 69.5 | 374 / 339 |
| 375 | 8 | 0.861 / 69.6 | 0.905 / 70.5 | 0.634 / 70.3 | 0.790 / 69.9 | 367 / 290 |
| 375 | 32 | 0.872 / 71.4 | 0.809 / 70.6 | 0.463 / 70.7 | 0.484 / 71.0 | 343 / 130 |

`perf_counter()` timed the build after fixture setup. Linux `getrusage(RUSAGE_SELF).ru_maxrss / 1024` includes imports, fixture storage and the returned frames. Cases ran sequentially on a shared machine, with other review checks overlapping part of the run. There was no warmup, repetition or CPU pinning. Geometry runs per released current row. Levels enumerates L+1 native positions and repeatedly slices, validates and computes each complete window, giving O(D×L) dense price-path work for D decisions and lookback L. Fewer complete windows mean fewer helper calls. The measurements characterize these synthetic runs and do not establish production latency.

## Approval boundary

Approval covers only this exact synthetic P1 patch. One call declares a fixture, source, instrument, fold, partition and registered window. Typed declarations and version IDs carry reproducible fixture metadata. They cannot authenticate source identity, actual historical release times, rights or custody. Full Mint acceptance, the missing warehouse lock and frozen fee artifacts, real-data admission, fitting, calibration, economic evaluation and profitability remain separate pending or blocked gates. This review used public source and generated fixtures. No acquisition, broker access, holdout access, recorder activation, trading, source commit or merge was part of it.
