# RESEARCH-020 revision 6 independent review

**Verdict — APPROVE for the exact synthetic patch.** Revision 6 preserves a one-nanosecond difference in represented UTC offsets and daylight-saving adjustments. I reproduced the revision 5 collision at both supported cadences. Revision 6 rejected all 36 independently tested mismatches and accepted all 36 genuine counterparts. Both exact Python files compiled before testing. The final combined suite passed **139 of 139 tests in 28.232 seconds**. I found no remaining defect in the reviewed change. [Issue #27](https://github.com/Mani520-sudo/nifty-ai-pro/issues/27)

## Verification through the public selector

I built two six-decision synthetic January 19 fixtures at each native cadence, using outer fold 0 and a one-native-bar outcome horizon. Both datasets had identical bars, decision columns, recipe, context, six feature-side hashes and label hash. Only their original decision indexes differed. I supplied each dataset to `training_eligibility` with either its own raw decisions or the other build’s decisions.

The timestamp witness used one UTC instant and two fixed offsets, both named CST. Their positive offsets were exactly 3,600,000,000,001 and 3,600,000,000,002 ns. I verified those values through `utcoffset().value` before selection, then repeated the comparison with both signs reversed. The four original-index forms were a mixed object index, a nested tuple label, a MultiIndex level, and an empty fixed-offset DatetimeIndex. The empty case exercised the dtype even with no materialized label.

| Candidate and case | Mixed dataset and witness | Genuine controls |
|---|---|---|
| Revision 5, original positive pair, four forms at 1 and 5 minutes | All 8 incorrectly accepted | 8 accepted |
| Revision 6, positive and negative pairs, both swap directions, four forms at both cadences | All 32 rejected for original-label mismatch | 32 accepted |
| Revision 6, signed DST adjustments differing by 1 ns, both cadences | All 4 rejected for original-label mismatch | 4 accepted |

The DST cases held UTC ticks, total UTC offset, timezone class and displayed name constant. Only the reported DST adjustment changed, from +17 to +18 ns or from −17 to −18 ns. This verified that the shared duration conversion reaches the DST part of timestamp identity as well as the UTC-offset part.

## Exact arithmetic and regression coverage

For a pandas Timedelta, `_offset_token` reads the stored tick and unit and converts the tick to a Python integer before multiplying by the unit count and nanosecond scale. For a Python timedelta it combines normalized days, seconds and microseconds with integer arithmetic. Neither path rounds through floating point.

My 55 independent integer assertions covered positive, negative and zero values, equivalent durations stored in seconds, milliseconds, microseconds and nanoseconds, signed sub-microsecond values, near-limit signed ticks in every supported pandas unit, and Python timedelta minimum and maximum. Coarse-unit cases whose scaled result exceeds signed 64-bit range returned the expected Python integer. `None` remained distinct from zero. Ten unsupported inputs raised `ValueError`, including pandas missing sentinels, raw NumPy durations, a picosecond input and a timedelta subclass.

The implementation diff and syntax-tree comparison identified **only `_offset_token`** as changed from revision 5. The test diff retained the 13 prior proposed methods and appended one. I reused the earlier independent evidence for exact decision-label identity, canonical integer purge boundaries, seven-table replay, scope-before-replay checks, and calendar and indicator formulas. The retained regression methods ran again in the combined suite. [Revision 5 evidence](https://github.com/Mani520-sudo/nifty-ai-pro/blob/760f4df1188a477e40c6873ad799ec9a1f64d8d2/reviews/RESEARCH-020-r5.md) · [Replay and scope evidence](https://github.com/Mani520-sudo/nifty-ai-pro/blob/2dc65def8a1a42c7d9036b8d5561da86baacc2e5/reviews/RESEARCH-020-r3.md)

## Artifacts and execution

| Item | Verified identity |
|---|---|
| Review instructions | `72c89aa466021021dd46b71c271832f182a15e0d` on `review/cts-codex` |
| Detached base | `80b937cf39dbffd2efe95efcb94ce7427edcfa11` |
| Issue snapshot | Updated `2026-12-05T18:49:51Z`. Sole fenced UTF-8 diff with CRLF normalized to LF and final LF retained |
| Exact patch | 37,983 bytes, SHA-256 `bdf066ae21fe3ebab789e5f8262ac23f7b18feb45d8780b1aa21ef163bb41a68` |
| Proposed implementation / test blobs | `cc8f75b94ae3bf116d38b21d62537ff8262d6bb2` / `506686d3ff22eb04e622be43eb655fafc3dbbf87` |
| Pinned dataset / test blobs | `1863417bf8cd3ee3db9b297e3291d0550613335f` / `72e5398546b74681c2bb08531fb3bb6fb61eb400` |
| Calendar / P2 outcomes blobs | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` / `cb5ccbaac17c80e060dcc56d94e3c99fa4bf17de` |
| Requirements lock | `60ad86b4a02427ba2c27d26e69b9c079164d7caa`. All 11 installed versions matched |

Codex applied the exact issue patch unchanged in a disposable detached checkout. Forward and reverse apply checks passed. The only additions were `research_evaluation.py` and `tests/test_research_evaluation.py`. The pinned runtime was CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. The compiler cache was directed outside the checkout.

```sh
python -m py_compile research_evaluation.py tests/test_research_evaluation.py
PYTHONPATH=.:tests python -W default -m unittest -v \
  test_research_evaluation test_research_dataset test_research_multiframe_integration \
  test_research_regime_integration test_research_volatility_integration \
  test_research_trend_integration test_research_shape_integration test_research_outcomes \
  test_research_integration test_candle_features test_candle_patterns test_trend_features \
  test_volatility_features test_regime_features test_multiframe_features test_level_features \
  test_external_context_features
```

The final suite ran once on the unmodified candidate: **14 proposed + 125 prior = 139 passed**. Independent probes were additional. Approval covers synthetic replay and represented label identity. Authentication of historical releases, original artifacts and complete timezone rules remains outside this evidence. The full repository suite and restricted Mint research profile were not run. Real-data admission and training remain unauthorized.
