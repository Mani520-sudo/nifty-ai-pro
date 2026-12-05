# RESEARCH-020 revision 5 independent review

**Verdict — CHANGES REQUIRED for the exact synthetic patch.** Both Python files compiled before testing. All 13 proposed tests and all 125 prior tests passed in one unmodified run. The revision 4 collection failure and the original −06:00/+08:00 timestamp collision are fixed. One precision defect remains in caller-row provenance. At both native cadences, the selector accepted a genuine dataset and raw decisions whose represented timezone offsets differed by one nanosecond. Eligibility states stayed identical in this reproduction. [Proposal](https://github.com/Mani520-sudo/nifty-ai-pro/issues/27) · [Revision 4 findings](https://github.com/Mani520-sudo/nifty-ai-pro/blob/e1078a923d69dd46a73b589a8c6cae829a67fc3b/reviews/RESEARCH-020-r4.md)

## Remaining defect

At lines 158–161 of the proposed `research_evaluation.py`, `_offset_token` reads only `days`, `seconds` and `microseconds`. On the pinned stack, the standard-library `datetime.timezone` accepts a `pd.Timedelta` as its fixed offset and returns the original nanosecond-precision value. The token drops its sub-microsecond remainder. Timestamp labels use that token at lines 169–171, and empty fixed-offset DatetimeIndex metadata uses it at lines 221–225.

```python
from datetime import timezone
import pandas as pd

t = pd.Timestamp('2024-01-19 12:00:00', tz='UTC').as_unit('ns')
def label(offset_ns):
    return t.tz_convert(timezone(pd.Timedelta(offset_ns, unit='ns'), 'CST'))

a = label(3_600_000_000_001)
b = label(3_600_000_000_002)
assert b.utcoffset().value - a.utcoffset().value == 1
```

I used the proposed January 19 six-decision fixture at one- and five-minute cadence, one native bar as the horizon, and outer fold 0. I built one dataset with each original decision index, keeping bars, decision columns, recipe and context identical. For the scalar case the index was `pd.Index([label, 1, 'id', 3, 4, 5], dtype=object, name='caller')`. Both genuine builds had identical feature and outcome hashes, as expected for original labels stored separately. I verified both offset values on the stored indexes after the builds. Both offset tokens were `(0, 3600, 0)`.

I supplied the second dataset with the first build’s raw decisions. The selector accepted the mix for each of four index forms at **both cadences**: mixed object index, nested tuple label, MultiIndex level, and empty fixed-offset DatetimeIndex. For the empty case I also verified that each stored dtype still exposed its distinct offset through `dtype.tz.utcoffset(None).value`. All eight intact counterparts passed. The evidence concerns two offsets directly observable on the supplied objects and requires no inference about timezone rules.

**Requested correction.** Retain the nanosecond remainder for pandas Timedelta offsets in the common offset/DST helper, or explicitly reject offsets outside a documented microsecond-only domain. Keep ordinary Python timedelta offsets exact. Add public-selector regressions for the two genuine builds above, including the empty dtype and intact controls. An offset difference of one microsecond was already rejected at both cadences.

## Verification of prior findings

| Check | Observed result |
|---|---|
| Revision 4 collection | Recompiling its exact test blob reproduced the line 239 trailing-plus SyntaxError. Both exact revision 5 files compiled successfully before any test was executed. |
| Revision 4 whole-hour collision | Reproduced acceptance of west/east mixed builds at both cadences using the revision 4 selector. Revision 5 rejected those mixes in mixed object indexes, nested tuples, MultiIndex levels and empty fixed-offset DatetimeIndexes. |
| Other timestamp controls | Revision 5 rejected unequal microsecond offsets, naive versus aware labels, changed storage unit, a fold-only difference at the same UTC tick, a DST-only difference with matching total offset, and the two sides of the New York autumn clock change. Across the focused revision 5 harness all 28 intact selections passed, 20 expected differences were rejected, and the eight nanosecond-offset mixes above were accepted. |
| Prior numeric precision | All 36 combinations of outer/inner fold, 1/5-minute cadence, integer/Python float/NumPy float64 supplied opening, and −1/0/+1 ns release returned the canonical integer result. A ready release immediately before the opening remained eligible. Equality and later releases were purged. |
| Prior original-index checks | Large mixed integer versus rounded float, nested labels, changed MultiIndex levels/codes, dtype, names, signed zero and distinct missing kinds retained their prior behavior. Repeated and typed-empty labels passed intact. Equal materialized ranges with different constructor metadata and equal dates with different frequency metadata were accepted as documented. |
| Earlier table mixtures | All 14 genuine-table/genuine-hash swaps, 14 freshly hashed reorderings and 14 stale-hash swaps failed across X, five provenance tables and labels. Borrowed releases, inconsistent prices, missing-origin X and false-unavailable outcomes were rejected. The independent intact-ledger oracle matched 29 calls. |

The 13 planner definitions matched the previous syntax trees. Relative to revision 4, the executable changes are confined to original-label and timezone token construction. The selector’s executable body and full dataset replay are unchanged. I reused the previous calendar and indicator evidence. Same-input replay compares a dataset with a declared synthetic witness. It does not authenticate the source or the timezone rule database.

## Artifact and execution record

| Item | Verified identity |
|---|---|
| Review inbox commit | `af47bfe7381ee9170771b7e16a98c74da39d74c4` |
| Detached research base | `80b937cf39dbffd2efe95efcb94ce7427edcfa11` |
| Issue #27 snapshot | Updated `2026-12-05T18:44:27Z`. Sole fenced UTF-8 diff, normalized CRLF to LF with final LF retained |
| Exact revision 5 diff | 33,977 bytes, SHA-256 `6782f344acaeae495002079472d7c6bfd43cfabda79dbe56348139299eddc074` |
| Proposed implementation / tests | `f9321a495980dbb55b6a5565481c863b8f1a56b0` / `fdf5c4a411337b0467b22f98b8d5b332cc2145e8` |
| Pinned dataset / tests | `1863417bf8cd3ee3db9b297e3291d0550613335f` / `72e5398546b74681c2bb08531fb3bb6fb61eb400` |
| Pinned calendar / P2 outcomes | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` / `cb5ccbaac17c80e060dcc56d94e3c99fa4bf17de` |
| Requirements lock | `60ad86b4a02427ba2c27d26e69b9c079164d7caa`. All 11 installed versions matched |

Codex applied the exact proposal to a disposable detached checkout. Forward and reverse apply checks passed. Only the proposed implementation and test file were added there. The following commands used CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. Compiler cache files were directed outside the checkout.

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

**Exact combined result: 138 passed in 20.119 seconds.** Independent probes ran outside that count. This review used public code and generated synthetic inputs only. The full repository suite and restricted Mint research profile were not run. Authentic historical release and original artifact evidence remain unavailable. This review grants no training or real-data admission.
