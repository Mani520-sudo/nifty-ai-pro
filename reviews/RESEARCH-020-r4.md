# RESEARCH-020 revision 4 independent review

**Verdict — CHANGES REQUIRED for the exact synthetic patch.** Both revision 3 precision reproductions are fixed. The submitted test module has a syntax error, and same-input replay still accepts two original timestamp labels with different local times and UTC offsets. The timestamp finding affects caller-row provenance. I found no resulting change to the eligibility ledger in that case. [Issue #27](https://github.com/Mani520-sudo/nifty-ai-pro/issues/27) · [Revision 3 review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/2dc65def8a1a42c7d9036b8d5561da86baacc2e5/reviews/RESEARCH-020-r3.md)

## Required changes

1. **Restore collection of the 12 proposed tests.** In the exact patch, line 239 of `tests/test_research_evaluation.py` ends with `self.assertEqual(select(f).training_state.iat[0],'eligible')+`. CPython raises `SyntaxError: invalid syntax` at the trailing plus. The requested 137-test invocation stopped while loading the first module, before it executed any test. The 125 prior tests passed separately in 12.604 s. As a diagnostic, I copied only the submitted test file outside the checkout and removed exactly that one character. Its 12 tests passed against the unchanged revision 4 implementation in 7.959 s. Correct the submitted file and run the combined 137 tests on that exact candidate.
2. **Bind original timestamp labels to their represented UTC offset.** Lines 172–174 of `research_evaluation.py` tokenize a pandas Timestamp using its storage unit, integer UTC ticks and `str(tzinfo)`. Two ordinary fixed-offset timezones can share a name. Pandas then compares the timestamp values by instant, so the second check at line 210 also accepts the pair.

   I used six synthetic decisions at each cadence and built two genuine datasets. The first original decision index was `pd.Index([west, 1, 'id', 3, 4, 5], dtype=object)`. The second substituted `east` for `west`. All seven table hashes matched, as expected for caller labels stored separately.

   ```python
   from datetime import timedelta, timezone
   import pandas as pd

   t = pd.Timestamp('2024-01-19 12:00:00', tz='UTC')
   west = t.tz_convert(timezone(timedelta(hours=-6), 'CST'))
   east = t.tz_convert(timezone(timedelta(hours=8), 'CST'))
   ```

   | Witness label | Stored label accepted by replay | Token for both |
   |---|---|---|
   | 2024-01-19 06:00:00−06:00 | 2024-01-19 20:00:00+08:00 | `('timestamp', 'datetime64[s]', 1705665600, 'CST')` |

   Passing the dataset built with the east label alongside the west-indexed raw decisions succeeded at both one- and five-minute cadence. A 14-hour difference in the original wall-clock representation went undetected. Include the exact UTC offset at the instant in the token and define the supported timezone identity when name, offset or fold matters. Add this cross-build regression and intact controls for both offsets. A narrower documented timezone domain with explicit rejection would also close this case.

## Precision and replay evidence

| Probe | Revision 3 | Revision 4 |
|---|---|---|
| Release one nanosecond before an outer or inner opening, caller supplying an equal NumPy float64 opening | Incorrectly purged at both cadences. The integer plan marked the same row eligible | Correct at both cadences. All 36 combinations of inner/outer, 1/5-minute, Python int/float or NumPy float64, and −1/0/+1 ns matched: eligible before opening, purged at equality and after |
| Mixed object index containing integer `9007199254740993` versus NumPy float `9007199254740992.0` | Admitted the other build’s index at both cadences | Rejected at both cadences for scalar, nested tuple and MultiIndex level labels. Intact builds passed |

The selector uses the reconstructed plan for both fold indexing and scope, and compares endpoint and release ticks with its integer opening. The 13 planner definitions matched the prior revisions by syntax tree. For original labels, Python and NumPy integers enter an integer token directly. Floats up to binary64 use their hexadecimal representation. The numeric token comparison distinguishes bool/int/float, the sign of zero, adjacent large integers and the four missing kinds tested. Float NaNs normalize within the documented float kind.

Independent checks also exercised repeated labels, typed empty indexes, MultiIndex levels including unused levels, changed position codes, missing codes, typed names, bytes versus text, timestamp/timedelta ticks and storage units. Intact DatetimeIndex and TimedeltaIndex passed. Unsupported categorical, period and interval indexes and a Decimal label failed through the public selector even with matching witnesses. Direct scalar probes also rejected complex, extended precision, unsupported nested contents and raw NumPy temporal scalars. The public docstring points to the bounded domain and explicitly documents rejection of unsupported labels.

**Scope of structural identity.** On genuine builds, replay accepted empty ranges `range(7, 7, 2)` and `range(11, 11, 3)`, singleton ranges `range(7, 8, 1)` and `range(7, 9, 2)`, and the same DatetimeIndex values with daily versus absent frequency. These pairs have identical materialized row labels. Start/stop/step and frequency metadata are outside the comparison as implemented. The contract should state that limit if these metadata are intentionally interchangeable.

**Earlier replay controls.** I reused the independent revision 3 drivers and ran them against the revision 4 implementation. Across both cadences, all 14 genuine-table/genuine-hash swaps, 14 freshly hashed reorderings and 14 stale-hash swaps failed across X, the five provenance tables and labels. Revision 4 rejected borrowed releases, reversed prices, inconsistent adjacent endpoints, missing-origin predictors, falsely unavailable outcomes, a missing or forged target, and inconsistent deadline/horizon/as-of declarations. The raw-bar ledger oracle matched 45 intact calls covering all nine supported cadence/horizon pairs, inner/outer folds and release boundaries. Other controls passed for required witnesses, wrong or partial input, context modes and signed zero, exact Decimal prices, typed empties, changed recipe, input ownership, and scope rejection before replay. Selection uses rebuilt outputs. Equivalent bar row numbering remained admissible. This establishes consistency with the supplied synthetic witness.

**Cost.** Median wall time over three warm calls, with disabled context and one decision per bar, was 69.0 ms for revision 4 selection on six one-minute opportunities, 242.9 ms on 30 one-minute opportunities, and 269.6 ms on 30 five-minute opportunities. Standalone builds of those same envelopes took 60.0, 222.4 and 224.5 ms respectively. Selection still incurs a full replay per call. No production performance claim follows from these session prefixes.

## Artifact and execution record

| Item | Verified identity |
|---|---|
| Review instructions | `9cf3d6c62b8573ce75bc5e8e47df1d21352d41ce` on `review/cts-codex` |
| Detached research base | `80b937cf39dbffd2efe95efcb94ce7427edcfa11` |
| Issue snapshot | Updated `2026-12-05T18:37:38Z`. Sole UTF-8 fenced diff, CRLF normalized to LF, final LF retained |
| Revision 4 patch | 30,554 bytes, SHA-256 `e6ad56371319f35ad5ecaf0f1f1301c97324e3884cb5667b64573dc89c43c361` |
| Proposed implementation / tests | `80da000c937d3aa9f5a4868948164207a3a2ebab` / `3d2f7161f9320bd04e8472923e5e0b779a0282bf` |
| Pinned dataset / tests | `1863417bf8cd3ee3db9b297e3291d0550613335f` / `72e5398546b74681c2bb08531fb3bb6fb61eb400` |
| Pinned calendar / outcomes | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` / `cb5ccbaac17c80e060dcc56d94e3c99fa4bf17de` |
| Requirements lock | `60ad86b4a02427ba2c27d26e69b9c079164d7caa`. All 11 installed versions matched |

Codex applied the exact diff unchanged in a disposable detached checkout. Forward and reverse application checks passed. Only the proposed implementation and test file were added there. The final invocation used CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5:

```sh
PYTHONPATH=.:tests python -W default -m unittest -v \
  test_research_evaluation test_research_dataset test_research_multiframe_integration \
  test_research_regime_integration test_research_volatility_integration \
  test_research_trend_integration test_research_shape_integration test_research_outcomes \
  test_research_integration test_candle_features test_candle_patterns test_trend_features \
  test_volatility_features test_regime_features test_multiframe_features test_level_features \
  test_external_context_features
```

The exact candidate has no passing 137-test run. The review used public source and generated synthetic fixtures. The full repository suite and restricted Mint research profile were not run. Authenticated historical releases and original artifact evidence remain unavailable. This review grants no training or real-data admission.
