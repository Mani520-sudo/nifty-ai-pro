# RESEARCH-020 revision 3 independent review

**Verdict — CHANGES REQUIRED.** The raw-input replay closes the previously reported contradictions. All 10 proposed tests and all 125 prior regression tests passed. Two independent cases still violate the contract. An accepted fold plan changes a release one nanosecond before test opening from eligible to purged. Separately, a dataset built with a different original decision label passes the exact-label check. Both reproduced on one- and five-minute bars. [Reviewed proposal](https://github.com/Mani520-sudo/nifty-ai-pro/issues/27)

## 1. An accepted fold plan changes the purge boundary

At lines 223–233 of the proposed `research_evaluation.py`, the selector rebuilds the plan for an equality check, then takes the fold from the caller’s plan. Dataclass equality accepts a NumPy float64 opening that compares equal to the original Python integer. Lines 246–247 subsequently compare integer release ticks with the caller’s scalar. NumPy rounds the release tick to float64 in that comparison. At this epoch adjacent float64 values are 256 ns apart.

I used the proposed `config()`, outer fold 0, six January 19 bars and a horizon of one native bar. I set the deadline to the third close, evaluation to the January 23 test opening, and the third bar’s release to one nanosecond before that opening. I changed only the type of the opening in the supplied plan.

```python
fold = plan.outer[0]
altered = replace(fold, first_test_open_ns=np.float64(fold.first_test_open_ns))
supplied = replace(plan, outer=(altered,) + plan.outer[1:])
assert supplied == plan
```

| Native cadence | Latest dependency release (UTC ns) | Test opening (UTC ns) | Canonical plan | Accepted supplied plan |
|---|---:|---:|---|---|
| 1 minute | 1705981499999999999 | 1705981500000000000 | eligible | purged_at_test_boundary |
| 5 minutes | 1705981499999999999 | 1705981500000000000 | eligible | purged_at_test_boundary |

This excludes a legitimately available opportunity. With the planner’s original integer values, the −1 ns, equality and +1 ns controls all returned the expected results. The calendar generation itself was correct.

**Requested correction.** Use the rebuilt plan’s fold for scope and selection, or strictly validate the type of every supplied field used for those decisions. Add a regression that supplies the equal-valued NumPy float and verifies either rejection or the canonical integer result at the three boundary ticks. Apply the correction to both outer and inner selection.

## 2. Two genuinely different original decision labels pass replay

At lines 185–189, `pd.testing.assert_index_equal(..., exact=True)` compares the original decision labels. For a mixed object index, this can compare an integer and a NumPy float after a lossy conversion. Both index objects below have the same name, dtype and inferred mixed-integer classification. Their first labels differ numerically by one.

```python
a = pd.Index([2**53 + 1, 1, 'id', 3, 4, 5], dtype=object, name='caller_row')
b = pd.Index([np.float64(2**53), 1, 'id', 3, 4, 5], dtype=object, name='caller_row')
assert int(a[0]) - int(b[0]) == 1
pd.testing.assert_index_equal(a, b, exact=True)  # passes on pinned pandas
```

I built two genuine datasets from the six-row fixture, changing only the decisions’ original index from `a` to `b`. The six feature-side hashes and the label hash matched as designed because original labels are carried separately. Passing the dataset built with `b` alongside the raw decisions indexed by `a` succeeded at both cadences. This misbinds caller-row provenance. Opportunity keys and eligibility states stayed identical in this reproduction.

**Requested correction.** Define an exact comparison for the supported original-label domain that preserves numeric values across mixed scalar types, including tuple or MultiIndex components. Alternatively, validate a narrower documented label domain at admission. Add the two genuine builds above as a rejection test alongside the intact duplicate-label, MultiIndex and typed-empty controls.

## Earlier findings and replay controls

I obtained revisions 1 and 2 from the issue edit history, verified their patch identities, and executed the earlier selectors on the same pinned dependencies. For revision 3 I passed the raw bars and decisions for the dataset being checked, plus explicit context. The observations below reproduced at both native cadences. [Prior findings](https://github.com/Mani520-sudo/nifty-ai-pro/blob/d71263025e168020b02d75f9ceb032fcebdee273/reviews/RESEARCH-020-r2.md)

| Witness | Earlier result | Revision 3 |
|---|---|---|
| Narrow the declared deadline or evaluation instant while retaining old labels, or borrow visible-origin labels for an absent origin | R1 accepted the inconsistent ledger | Rejected |
| Recompute fingerprints after dropping the target value or column, putting target in X, backdating availability or declaring a 5,758-minute cross-session horizon | R1 accepted | Rejected |
| Use the timely build’s genuine labels and hash with the delayed build’s witness and provenance | R2 returned eligible for a row whose true release was at test opening | Rejected. Intact delayed build purged the row |
| Borrow labels from reversed OHLC with identical version IDs, or replace a single adjacent endpoint with its internally consistent return, movement and target | R2 accepted a ready row whose binary target changed from 1 to 0 | Rejected the authentic borrowed table and the freshly hashed row |
| Replace a genuinely ready row with a missing target’s unavailable state and cleared payload | R2 returned label_unavailable | Rejected. A genuinely missing target remained unavailable |
| Substitute X and its genuine hash from a missing-origin build while keeping ready provenance | R2 marked the first row eligible | Rejected |

- **All seven tables.** I independently swapped X, decisions, trend, volatility, regime, multiframe and labels, one table at a time, between full and missing-origin builds with identical opportunity keys. All 14 genuine-table/genuine-hash swaps, 14 reversed-row swaps with freshly recomputed hashes, and 14 stale-hash swaps were rejected across the two cadences. Changing only the X column-axis name preserved the canonical digest and still failed the exact frame comparison. Inspection confirmed that selection reads the rebuilt labels and returns the rebuilt X index.
- **Intact selection.** An independent check derived readiness directly from the witness timestamps, origin cutoff, deadline, evaluation instant, intervening slots and releases, then applied the fold boundary. It matched all 45 intact selector calls across the two drivers. These covered the nine supported integral horizon/cadence pairs, inner and outer selection, partial prefixes, missing bars, empty decisions and both context widths. All supplied opportunities and the typed state/boolean output were preserved. At the target decision cutoff, release −1 ns and equality made the target visible; +1 ns left it unavailable at that decision. At the canonical test opening, a ready label released −1 ns was eligible; equality and +1 ns were purged.
- **Schema, witnesses and scope.** Omitting each required witness argument failed. Tests rejected differing empty or partial witnesses, changed decision label names or order, wrong key names, wrong typed-empty key levels, changed predictor schema, helper versions, provenance ordering, scheduled count, snapshot, lookback and trend recipe. Invalid horizon, deadline and as-of controls failed. A counting stub confirmed that invalid fold selections, partition mismatch and an out-of-training day failed before the builder ran. All 13 planner definitions had identical syntax trees in revisions 1, 2 and 3. The proposed calendar tests passed, including the January 20 scheduled embargo and January 23 opening. I reused the earlier calendar-oracle evidence for the unchanged planner.
- **Representation and ownership.** Disabled, enabled-empty and populated context produced the expected 68/71 predictors. A change from negative to positive zero in visible context failed replay. Exact Decimal quarter-values passed; an inexact Decimal and a numeric witness supplied under the original-Decimal recipe failed. Duplicate original MultiIndex labels survived intact replay. Input bars, decisions, context and the supplied tables compared equal to their pre-call copies in the ownership checks. Changing only the bar DataFrame’s positional index produced the same outputs and was accepted. This illustrates the documented limit: replay establishes consistency with a witness and declared recipe. It does not authenticate a historical release, an original artifact or a recipe supplied elsewhere.

## Cost of replay

Median wall time in milliseconds after one warm-up and three timed calls per operation. Each fixture contained one generated session prefix with context disabled, one decision per bar and a native-bar horizon. The selector timings start with an already-built envelope. The standalone build column gives the additional cost a caller incurs to create that envelope.

| Native cadence | Opportunities | Approved dataset build | R2 selector | R3 selector including replay |
|---|---:|---:|---:|---:|
| 1 minute | 6 | 59.27 | 6.86 | 70.89 |
| 1 minute | 30 | 234.87 | 12.43 | 246.28 |
| 5 minutes | 30 | 223.03 | 12.45 | 238.27 |

On the 30-row fixtures, revision 3 selection took about 19–20 times as long as revision 2. It rebuilt the full dataset on each call, then verified seven tables. These small synthetic measurements establish the cost observed here; production throughput was unmeasured.

## Artifacts and execution

| Item | Verified identity |
|---|---|
| Review inbox commit | `a554b5b67dc1e56ef7cb67db5d8b52154375edc7` |
| Detached research base | `80b937cf39dbffd2efe95efcb94ce7427edcfa11` |
| Issue #27 revision 3 | Updated `2026-12-05T18:22:11Z`. One fenced diff, CRLF normalized to LF, final LF retained. Current body and edit-history snapshot produced the same patch |
| Revision 3 patch | 24,010 bytes, SHA-256 `7ac69588af8ee76e4f19d33b822bc87fd01e285cf72835f6aaab3fa8f686ef36` |
| Proposed implementation / test Git blobs | `89a1e341b6a26d8af9dd69a84e317f62629113e4` / `7b221806644318dfe982ac400dc385d577d9ca1f` |
| Approved dataset / test Git blobs | `1863417bf8cd3ee3db9b297e3291d0550613335f` / `72e5398546b74681c2bb08531fb3bb6fb61eb400` |
| Calendar / P2 outcomes Git blobs | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` / `cb5ccbaac17c80e060dcc56d94e3c99fa4bf17de` |
| Lockfile blob | `60ad86b4a02427ba2c27d26e69b9c079164d7caa`. All 11 installed versions matched |
| Earlier patch SHA-256, r1 / r2 | `edb4a91f713998bd471c9eb7d3843653a024f2960f6a9884ec2f03b616bd19a4` / `a2ffea0dc4a7f668ab685f15c8cf1b3336d5e0202432382ccadfdefed2a946fa` |

Codex applied the unchanged proposal in a disposable detached checkout. Forward and reverse application checks passed. Only `research_evaluation.py` and `tests/test_research_evaluation.py` were added there. I found no previously completed local revision 3 review. I ran the requested final regression once with CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5.

```sh
PYTHONPATH=.:tests python -W default -m unittest -v \
  test_research_evaluation test_research_dataset test_research_multiframe_integration \
  test_research_regime_integration test_research_volatility_integration \
  test_research_trend_integration test_research_shape_integration test_research_outcomes \
  test_research_integration test_candle_features test_candle_patterns test_trend_features \
  test_volatility_features test_regime_features test_multiframe_features test_level_features \
  test_external_context_features
```

**135 passed in 15.578 seconds**, with deprecation warnings. Independent witnesses and timings are additional to that count. This review used public code and generated synthetic inputs only. The full repository suite and restricted Mint research profile were not run. Authentic historical release and original-artifact evidence remain unavailable. This verdict grants no training or real-data admission.
