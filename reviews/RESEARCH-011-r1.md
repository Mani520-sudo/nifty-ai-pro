# RESEARCH-011 revision 1 — Synthetic point-in-time feature adapter

**CHANGES REQUIRED.** The prices, features, availability masks and decision metadata agreed with the independent as-of reconstruction on all 2,052 decision rows tested. The release blocker is in provenance validation. The adapter emits a candidate frame even when the caller supplies a missing partition, normalization rule or release basis. Revision 2 can stay within the two proposed files.

## Findings and acceptance for revision 2

**1. Require scalar text before testing the four scope fields.** In `research_integration.py:103–112`, three comparisons use inequality directly on the supplied lineage value, and the window match uses equality directly on the supplied opening. A NumPy masked scalar propagates a missing comparison result whose truth value is false. On a four-row generated fixture I set each of `partition`, `normalization` and `release_basis` to `np.ma.masked` in turn. All three calls succeeded, returned four feature rows and retained the missing value in the returned lineage. Calendar eligibility still ran. What failed was the requirement for an explicit, matching declaration.

A second reproduction uses ordinary one-element NumPy arrays. In separate two-row calls, wrapping the otherwise correct string for any of those three fields or `FeatureSpec.window_open` in `np.array([value])` passed validation. Changing `array[0]` after the call changed the corresponding value inside the returned frozen spec or lineage. The feature rows still described the original window and partition. An in-memory result can therefore lose its own provenance through a caller-held reference.

Minimal reproduction in the applied checkout, with `PYTHONPATH=.:tests`:

```python
from dataclasses import replace
import numpy as np
from test_research_integration import build, fixture

bars, decisions, spec, lineage = fixture(n=4)
for field in ("partition", "release_basis", "normalization"):
    bad = replace(lineage, **{field: np.ma.masked})
    result = build(bars, decisions, spec, bad)
    assert len(result.X) == 4
    assert getattr(result.lineage, field) is np.ma.masked

opening = np.array([spec.window_open])
result = build(bars, decisions, replace(spec, window_open=opening), lineage)
opening[0] = "00:00"
assert result.spec.window_open[0] == "00:00"
```

Use the existing strict `require_text` validator on all four values before equality or schedule matching. Retain exact enum and calendar comparisons. Add regression cases for masked values, one-element arrays, and valid scalar strings, including a typed empty decision prefix. Reject invalid declarations with `ValueError` before returning a frame. Caller assertions about fixture lineage alone still cannot authenticate real inputs.

**2. Isolate the two output index objects.** Lower impact, reproducible on valid inputs. Lines 189, 221 and 228 give both output frames the same pandas `Index` instance. With the proposed fixture, `result.X.index is result.decisions.index` was true. Assigning `result.X.index.name = "changed"` also renamed the decision metadata index. Downstream `reset_index()` on the decision table would then materialize the key under the changed name. The values and row ordering at construction were correct. Give the metadata frame its own copy of the index and add a test that renaming the feature index leaves the metadata key named `decision_id`. This makes the independent-copy promise at line 57 hold for normal pandas index operations.

## Reviewed artifacts

I fetched the review inbox at `fca9bbe3074cd4d61a1671c6a8de3127f474ae28` and used the complete patch from issue 18, updated 2026-12-05 16:25:56 UTC. I extracted the sole fenced diff from the API response body, normalized CRLF to LF, retained the terminating LF and encoded it as UTF-8. The result was **22,802 bytes**, SHA-256 **`b421ca5d65f4d8dfd2ac21436e7fe87e5561c0943f46ab7389d0c1809b863625`**. Both `git apply --check` and unmodified `git apply` succeeded in a disposable detached checkout. [Issue 18](https://github.com/Mani520-sudo/nifty-ai-pro/issues/18) · [Prior P1 audit](https://github.com/Mani520-sudo/nifty-ai-pro/blob/a920ab224579903b1ff9f0a1ffea978c74bb55ff/reviews/RESEARCH-010-r1.md)

| Verified object | Git SHA |
|---|---|
| Research base | `30a2e1b9d6c95339b6d071e7bceae05f81c0a945` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| level_features.py | `768cafc32b941ac426ebc6330446fef266473ed4` |
| external_context_features.py | `89d5d0827cc9c471ecf23c1e3a38778beedfd5c0` |
| warehouse_plan.py | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` |
| pilot_sessions.py | `e78cbfa2cb5aab34b0ae641ec7eca3d54e3d30cb` |
| Added research_integration.py | `111998c3516c60f8f33b6378e3b69f5d2b45602a` |
| Added tests/test_research_integration.py | `b9b53f50396b01f5a0020ebaada217719403a834` |

The last two paths were the only additions. Tracked and staged diffs against the research base were empty after application and execution. Existing source has no call to the new adapter. The baseline CLI, warehouse path, eight prior helpers, admission code and risk controls retain their base blobs. The patch supplies an in-memory opt-in interface. Its feature and decision outputs contain no outcome labels, future returns or P2 code.

## Independent reconstruction and causal checks

I built UTC instants from explicit local opening and closing clocks with a fixed +05:30 offset. Each grid starts one native step after opening and ends at the registered close. Neither the adapter grid function nor the project calendar generated the expected timestamps. Both context settings were checked on each full grid.

| Generated session and partition | Window in IST | Full decisions at 1m / 5m |
|---|---|---:|
| 2024-04-09 ordinary development | 09:15–15:30 | 375 / 75 |
| 2024-03-02 exceptional split, development | 09:15–10:00 | 45 / 9 |
| 2024-03-02 exceptional split, development | 11:30–12:30 | 60 / 12 |
| 2025-02-01 exceptional Saturday, validation | 09:15–15:30 | 375 / 75 |

For each decision, the oracle rescanned the input rows. It selected only bars closing by the evaluated close and released by the exact cutoff. It computed geometry from the current bar. For levels it looked up each of the three required prior timestamps by native step, took their minimum low and maximum high, and computed the two signed distances, channel position, inclusive touches and close category. It used exact rational arithmetic on represented prices, rounding only the emitted numeric outputs. For context it separately scanned the releases, selected the largest eligible (observation time, release time) pair, then compared observation age in integer nanoseconds against the declared limit. The oracle did not call the geometry, levels or as-of helpers.

All **44,118 feature and metadata cells** matched, including missingness. The 13 base fields comprise four geometry fractions, five level numbers, three nullable booleans and one string close state. Enabling context adds three float64 fields. The seven metadata columns are close, cutoff, bar state, levels state, visible current version ID, context state and visible context version ID. I checked column order, output dtypes, UTC nanosecond metadata, the unique decision-ID index, the original repeated MultiIndex labels and scheduled counts. Source position, version IDs, timestamps, eligibility states and labels are absent from the predictor columns. Bar IDs and context IDs identify supplied versions within one call. Fixture, instrument, units, source and fold are caller declarations. The adapter cannot detect a mislabelled feed that conforms to the schema.

- **Prices and availability.** The paths included adjacent unsigned integers around 2⁵³, flat candles, absent native slots, exact-cutoff release, release one nanosecond late and recovery two native periods later. An unreleased current candle masked geometry and levels. A released current candle retained geometry when warmup or a missing prior slot prevented levels. A missing slot stayed in the decision ledger and its neighbors did not become adjacent. Separate checks covered heterogeneous integer/float columns, nullable numeric types, subnormal prices and final float64 overflow rejection. Exact comparisons remained meaningful even when displayed support and resistance rounded to the same float. Flat geometry and zero-width channels had the expected output masks.
- **Context.** I used shuffled observations with repeated source index labels, revisions of one event, a later revision of an older event, delayed releases, tied cutoff equality and one-nanosecond edge cases. A release of a newer event superseded the older event under the independent selection rule. Stale and not-yet-available rows masked all three context numbers and their version ID. With a 120-second limit the observation was ready at 120 seconds and stale one nanosecond later. A ready negative floating zero retained its sign. The event window included its endpoints and rejected pre-roll, post-window events and a prior split-window event. Disabled context had 13 fields and state `disabled`; an enabled typed empty stream had 16 and state `not_yet_available`. A ready context value could coexist with an unavailable current price. Training eligibility requires a separate decision.
- **Timestamp conversions.** Tests mixed seconds, milliseconds, microseconds and nanoseconds across columns with UTC, Asia/Kolkata, America/New_York, Asia/Tokyo and Europe/Paris displays. Comparisons used the represented instant. Cutoffs before close or at the next native close failed validation. A delayed version became eligible at equality. One nanosecond later than cutoff remained unavailable.
- **Prefix invariance.** On additional paths of up to 12 decisions spanning the regular session and both split windows at both cadences, I checked every cut, including empty and full prefixes. At each of **75 cuts** I compared both X and decision metadata four ways: with only released input versions, with full inputs and a prefix of decisions, after changing prices/context values and moving releases that were still in the future, and after adding a future context revision plus a previously absent native row released after cutoff wherever the fixture contained that slot. All **300 paired frame comparisons** passed exactly. Full-grid rows above received independent cell-by-cell checks. Input bars, decisions and context retained their original values, dtypes and indexes. A previously absent row and an existing unreleased row had the same as-of state and no visible version ID. I found no future-price or retrospective-presence leakage on these valid inputs. A malformed future OHLC row or nonfinite future context can reject even an empty or earlier prefix because validation covers the batch.
- **Rejections and scope.** A separate run observed **78 expected ValueErrors** across calendar days (13), specs (6), lineage (8), bar schemas/IDs/times (10), decision schemas/IDs/times (8), price types/bounds (8), context data (12), context pairing/specs (7), split-window mixing (3), overflow (1) and invalid future inputs (2). Calendar tests used only constructed date metadata, including all five registered probe dates, both validation embargo edges, a weekend, holiday, sealed pre-CAS and CAS dates, and both ends outside the reviewed range. Additional checks included missing/extra/duplicate columns, unsorted or repeated closes, repeated version or decision IDs, release before event, missing interior or first decisions, unknown window, wrong partition, forbidden OHLC dtypes, ambiguous context revisions, invalid source/fixture/fold, empty bars and empty decisions. The missing and array-valued declarations in finding 1 are additional, unexpected acceptances.

## Execution and warnings

Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. The default site had pandas 2.2.3 and NumPy 2.3.5. I used a disposable virtual environment with all 11 versions from the base's `requirements.lock`. The following commands ran from the detached research root with that interpreter selected.

```sh
PYTHONWARNINGS=always PYTHONPATH=.:tests python -m unittest -v test_research_integration
PYTHONWARNINGS=always PYTHONPATH=.:tests python -m unittest -v test_candle_features test_candle_patterns test_trend_features test_volatility_features test_regime_features test_multiframe_features test_level_features test_external_context_features
```

| Suite | Passed | Failures / errors | Suite elapsed |
|---|---:|---:|---:|
| Proposed integration methods | 8 | 0 / 0 | 0.709 s |
| Prior geometry, patterns, trend, volatility, regime, multiframe, levels and context methods | 67 (8+4+10+12+8+9+8+8) | 0 / 0 | 1.853 s |

The eight methods cover role/schema alignment, delayed releases, missing slots, optional context, prefix/original-index retention, flat/exact integers, calendar barriers and strict/empty input handling. The prior tests exercise the individual helpers on generated fixtures. One volatility method starts a local interpreter to test decimal-context isolation. No estimator or real-data pipeline ran. With warnings forced to `always`, the new suite emitted zero warnings. The prior suite logged 13,900 occurrences of the same NumPy generic-timedelta deprecation, including 13,893 attributed to the existing multiframe helper. The independent oracle logged 6,776 occurrences from its fixture and oracle timestamp arithmetic; the edge probes and benchmark fixture construction also emitted that deprecation. These counts include repeated execution of the same lines.

## Synthetic benchmark

Each table cell gives **adapter elapsed seconds / process peak RSS in MiB** for one fresh Linux process. `time.perf_counter()` bracketed a single build after imports and fixture creation. `resource.getrusage(RUSAGE_SELF).ru_maxrss / 1024` was read immediately afterward and includes the interpreter, dependencies, fixtures and returned frame. These are single observations under shared cloud scheduling. No warmup loop, CPU pinning or allocation profiler was used.

The prices were integer OHLC on a 375-minute session with cutoff two seconds after close and ordinary release one second after close. For the impaired runs, zero-based closes with index mod 53 equal to 7 were removed, and releases with index mod 37 equal to 4 were delayed by two native steps. Optional context supplied one observation every fifth decision, released at its cutoff, with an age limit of eight native steps.

| Decisions / cadence | Lookback | Complete, context off | Complete, context on | Missing/late, context off | Missing/late, context on | Ready levels, complete / impaired |
|---|---:|---:|---:|---:|---:|---:|
| 75 / 5m | 1 | 0.173 / 70.6 | 0.163 / 69.4 | 0.146 / 69.8 | 0.143 / 70.6 | 74 / 66 |
| 75 / 5m | 8 | 0.161 / 71.0 | 0.156 / 70.3 | 0.126 / 70.8 | 0.125 / 69.5 | 67 / 48 |
| 75 / 5m | 32 | 0.179 / 70.9 | 0.132 / 70.4 | 0.086 / 70.6 | 0.085 / 69.6 | 43 / 18 |
| 375 / 1m | 1 | 0.783 / 70.2 | 0.803 / 71.5 | 0.738 / 70.8 | 0.733 / 70.3 | 374 / 339 |
| 375 / 1m | 8 | 0.833 / 69.7 | 0.803 / 71.6 | 0.648 / 71.3 | 0.704 / 71.1 | 367 / 290 |
| 375 / 1m | 32 | 0.850 / 70.8 | 0.811 / 70.9 | 0.444 / 69.5 | 0.472 / 70.9 | 343 / 130 |

The adapter calls geometry separately per released current row. After warmup it constructs up to L+1 positions per eligible current row, then slices, validates and computes levels again for each complete window. This costs O(D×L) work in the dense case for D decisions and lookback L, in addition to input validation and optional context sorting. Missing dependencies skip expensive helper calls, which explains why fewer ready levels can produce shorter runtimes. RSS is a process high-water mark. These measurements do not establish production latency or memory capacity.

## Scope of the decision

Re-review the two narrow validation and output-isolation changes against the same causality checks before accepting synthetic P1. Full Mint acceptance, source rights and real-data admission, the missing warehouse lock and frozen fee references, training, calibration and profitability remain separate pending or blocked gates. This review used generated fixtures and public source only. It involved no model fitting, sealed holdout access, acquisition, recorder activation, broker calls, spending, source commits or merges.
