# RESEARCH-020 revision 2 independent review

**Verdict — CHANGES REQUIRED.** The calendar planner matched the independent schedule oracle, all 133 regression tests passed, and revision 2 rejected the three original revision 1 reproductions. The eligibility function still admitted contradictory rows at both the one-minute and five-minute cadences. In the most consequential case, a label whose true release was exactly at the next test opening changed from `purged_at_test_boundary` to `eligible`. The reproduction used two genuine synthetic builds and their original table fingerprints. [Issue #27](https://github.com/Mani520-sudo/nifty-ai-pro/issues/27)

## Findings

### 1. An unavailable dependency can be reported as already released, defeating the purge

**Location.** In `research_evaluation.py`, lines 250–268 retain visible IDs, lines 286–288 check the label’s own availability timestamp, and lines 315–322 bind IDs and select the training row. An unavailable decision also supplies evidence: if a ready path contains a version for that slot, its release must have been *after* the cutoff at which the slot was unavailable.

**Reproduction.** Use the proposed `config()`, outer fold 0, and six fixture bars on January 19. Use the native cadence as the horizon, the third bar’s close as the inclusive deadline and the January 23 test opening as the evaluation instant. Build a timely dataset. Build a second dataset with only the third bar’s release delayed to the test opening. Its preceding label is ready as of evaluation but correctly purged. Replace the delayed dataset’s `labels` and `label_hash` with the timely dataset’s originals. The retained decision table still records the target slot as unavailable. Its own label is after deadline in both builds, so that row introduces no difference in the expected state.

| Cadence | Borrowed latest release, UTC on Jan 19 | Target decision cutoff, UTC on Jan 19 | Delayed build | Mixed result |
| --- | --- | --- | --- | --- |
| 1 minute | 03:48:01 | 03:48:02 | purged_at_test_boundary | **eligible** |
| 5 minutes | 04:00:01 | 04:00:02 | purged_at_test_boundary | **eligible** |

The mixed ledger claims every dependency was available one second before the target’s own decision recorded it unavailable. This contradiction can be detected without the original bars. A reverse-direction check also failed: on an intact all-visible path, I changed a ready label to `outcome_unavailable`, cleared its payload and recomputed the label digest. The selector returned `label_unavailable` even though every required version was visible by evaluation.

**Correction and regression.** Retain the cutoff and visibility evidence for each slot. Reject a ready path if any unavailable slot has a cutoff at or after the path’s claimed latest release. When every required slot is demonstrably available by evaluation, reject a claim that a dependency is missing or unreleased. Test both mixed-build cases above, equality at the unavailable slot’s cutoff, and a genuine late target released strictly after that cutoff. The latter can legitimately become ready later.

### 2. A single immutable bar version can carry two different closes and reverse the binary target

**Location.** Lines 289–304 recompute a return from the prices supplied by that label. Lines 305–319 compare version IDs across rows. Neither step binds an endpoint’s price to other evidence for the same version.

**Reproduction.** With the same six-bar fixtures, reverse the order of each OHLC column in a second build while retaining timestamps, IDs, cutoffs and outcome specification. Put that build’s labels and original label hash beside the first build’s X and provenance. For `b1 → b2`, the visible native closes in X are **102 → 103**. The borrowed label says **105 → 104**, with binary target **0**. Both the one-minute and five-minute selectors returned **eligible**. The intact first build’s target was **1**. In a second probe, I replaced only that ready row’s prices, movement, return and target and recomputed the label hash. The preceding label now reports a target close of **102** for `b1`, and its successor reports an origin close of **105** for that same `b1`. The selector again marked the row eligible. This second contradiction can be detected from labels alone.

**Correction and regression.** Require one represented close for each immutable endpoint version across the dataset. Where multiframe provenance identifies a visible native close for that same slot, reconcile it with the label endpoint as well. Cover both the whole-table mix and the individually coherent, freshly hashed row. Compare only measurements that actually identify the same slot and version; an unavailable native feature supplies no price evidence.

### 3. Predictors from a missing-origin build can pass beside ready decision provenance

**Location.** Lines 218–234 verify the X and decision schemas, alignment and separate digests. Lines 250–258 and 272–278 determine origin visibility from decisions. The result can authorize a predictor row that contradicts its own reported visibility.

**Reproduction.** Build the same six opportunities twice, once with all bars and once with the first bar absent. Start with the full dataset, replace only X and its stored X digest with the missing-origin build’s originals, and retain the full build’s decisions, outcomes and their genuine digests. Both builds have identical opportunity keys. At the first decision, the missing-origin build returns `label_unavailable`. The mixed envelope returns **eligible** at both cadences. Its decision says `ready`, but X has `geometry__zero_range = <NA>`. The pinned builder always emits a concrete boolean for that field when the current bar is visible, including a zero-range bar. The complete fixture has `False` at that slot. See `research_integration.py` lines 193–218.

**Correction and regression.** Reconcile a ready decision with the current-bar geometry that the pinned builder guarantees. Test swapping only X and its authentic-in-build digest, including a genuine flat bar and a missing bar. Keep legitimate warmup and unavailable optional features eligible according to their existing rules.

These findings rely on contradictions visible *within* the supplied envelope. Table digests detect changes relative to a stored fingerprint. Source authentication, original artifact evidence, and adequate coverage still require independent evidence. A consistently fabricated dataset can satisfy internal checks.

## Revision 1 reproduction and revision 2 controls

I replayed the original focused witnesses in a separate revision 1 checkout on the pinned research base. The revision 1 diff SHA-256 was `edb4a91f713998bd471c9eb7d3843653a024f2960f6a9884ec2f03b616bd19a4`. Its implementation and test blobs were `0b98fee7802847426d957fdd2e4ec3d16635d420` and `345c959f8c9e2f57b44ecc47da0eb486ef0ab913`. [Original review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/d196196c1c3e9e1ab740f4dfa1a889cd5f60f0e3/reviews/RESEARCH-020-r1.md)

| Original witness | Revision 1 replay | Revision 2 replay |
| --- | --- | --- |
| Narrow only the declared deadline or evaluation instant, including an as-of one nanosecond before a delayed target release | Admitted rows that a direct build marked after deadline, target not reached, or outcome unavailable | Rejected mismatched envelopes. Intact inclusive equality and ±1 ns controls agreed with P2 |
| Borrow genuine labels and their hash from a dataset with a visible origin while retaining missing-origin decisions | Changed the missing-origin opportunity to eligible | Rejected missing-origin and changed-visible-ID mixes. Findings 1–3 describe different mixtures |
| Supply fresh hashes for malformed contents | Admitted target in X, missing target value or column, availability before target, and a 5,758-minute horizon crossing the weekend | Rejected those cases and unsupported 5,759/5,760-minute horizons ending at/after the test opening |

**Planner.** The 13 planner dataclasses and functions had identical Python syntax trees in both revisions. A separate oracle enumerated the public development calendar from weekdays, closures, special sessions and probe exclusions. It calculated IST openings as integer UTC ticks. On one directed plan and 36 seeded plans (seed 202012), all **562 folds** matched complete train, test, embargo and first-opening results. All **37 calibration spans and gaps** matched. The checks covered three and four outer/inner folds, train expansion, inner containment and one to four full scheduled embargo sessions. They exercised January 20’s special Saturday, January 22’s closure, March 2’s split session, May 18’s Saturday, November 1’s evening opening, and the April 10 probe before the April 11 holiday. A probe could count toward a scheduled embargo while remaining excluded from study rows. **34 invalid plans** were rejected, including insufficient folds, overlap, bad containment, non-expanding spans, insufficient embargo, invalid calibration, fixed validation and sealed scope declarations. Scope rejection used public dates only.

**Intact ledger.** A separate oracle rebuilt P2 readiness from generated native bars, every intervening slot, decision cutoffs, deadline, evaluation instant and maximum contributing release. It then compared target and release ticks with the selected fold opening. Across **110 calls and 430 opportunities**, both sides returned **205 eligible, 185 label unavailable, 40 purged**. The tests covered outer and inner folds, both cadences, missing and delayed origins and targets, partial prefixes, split sessions, context enabled/disabled, empty context, and typed zero-row outputs. X contained 68 or 71 ordered predictors and no outcome columns. The output preserved every supplied index and contained only the typed training state and eligibility flag. Input fingerprints were stable. The full scheduled denominator stayed on the dataset; a partial prefix alone cannot establish sample coverage.

**Boundary and malformed-input controls.** An intact target release one nanosecond before the test opening was eligible. Equality and one nanosecond after were purged. An intact in-window endpoint cannot reach a different session’s opening across the mandatory embargo. Forged cross-session horizons were rejected before selection, and ±1 ns alterations to an allowed endpoint failed exact elapsed-time validation. P2 deadline, target and release equality were inclusive at evaluation. Direct builds checked precedence for outside-window, after-deadline, origin-unavailable, target-not-reached and missing/unreleased outcomes. A split-window fixture with no bars confirmed outside-window precedence over deadline and origin checks.

The intact-ledger driver also produced **25 expected rejections** for scope, plan, key, count, missing ledger, stale hash and related controls. A revision-specific driver produced **48 additional expected rejections**, including overlapping checks. These covered declared horizon/cadence, field order and dtype, missing ready payload, nonready payload with a value, leaked target in X, decision hash and cutoff alignment, origin version mismatch, and wrong, repeated, reused or out-of-order IDs on overlapping paths. All allowed integral horizon/cadence pairs retained the supplied rows.

**Binary64 checks.** Five intact endpoint pairs covered increasing, decreasing and equal minimum-subnormal prices, adjacent doubles near 1, and the represented values of 0.1 and 0.3. Exact rational arithmetic on the represented endpoints independently matched movement, target and the hexadecimal representation of the emitted return. Fresh digests did not admit a one-ULP return change, a flipped binary target, or a negative-zero return for a flat path whose expected return was positive zero. Finding 2 concerns the identity of the endpoint prices used in that calculation.

## Reviewed artifacts and execution

| Artifact | Verified value |
| --- | --- |
| Review inbox commit | `093ac01ca4493f771787432b9202e23cb38d6e20` |
| Detached research base | `80b937cf39dbffd2efe95efcb94ce7427edcfa11` |
| Issue #27 snapshot | Updated 2026-12-05 18:14:56 UTC. One fenced diff, normalized CRLF to LF with final LF retained |
| Exact patch | 23,725 UTF-8 bytes, SHA-256 `a2ffea0dc4a7f668ab685f15c8cf1b3336d5e0202432382ccadfdefed2a946fa` |
| Proposed implementation / tests | `63458455bbe194f33fe77ce77a40b83d43dd55e0` / `aaf7bc6c5d1e7836e3cba6d3cdd4fdc678aee079` |
| Pinned dataset / tests | `1863417bf8cd3ee3db9b297e3291d0550613335f` / `72e5398546b74681c2bb08531fb3bb6fb61eb400` |
| Calendar / P2 outcomes | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` / `cb5ccbaac17c80e060dcc56d94e3c99fa4bf17de` |
| Requirements lock | `60ad86b4a02427ba2c27d26e69b9c079164d7caa`, all 11 installed versions matched |

The exact diff passed `git apply --check`, applied unchanged in the detached checkout and passed `git apply --reverse --check`. The working-tree additions were `research_evaluation.py` and `tests/test_research_evaluation.py`. The previously approved dataset implementation supplied the input contract. [Approved dataset review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/d196196c1c3e9e1ab740f4dfa1a889cd5f60f0e3/reviews/RESEARCH-019-r2.md)

I ran the independent drivers with the locked interpreter and each revision’s checkout on `PYTHONPATH`. The driver names below refer to disposable review scripts. The regression command ran once on revision 2 under CPython 3.12.14, Linux x86_64, pandas 2.3.3 and NumPy 2.5.5.

```sh
# From the respective review scratch directory, with the locked Python active
PYTHONPATH=audit:audit/tests python findings.py           # revision 1
PYTHONPATH=audit:audit/tests python inconsistent20.py     # revision 1
PYTHONPATH=audit:audit/tests python calendar20.py
PYTHONPATH=audit:audit/tests python ledger20.py
PYTHONPATH=audit:audit/tests python controls.py
PYTHONPATH=audit:audit/tests python contradictions.py
PYTHONPATH=audit:audit/tests python origin.py

# From the revision 2 research checkout
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v \
  test_research_evaluation test_research_dataset test_research_multiframe_integration \
  test_research_regime_integration test_research_volatility_integration \
  test_research_trend_integration test_research_shape_integration test_research_outcomes \
  test_research_integration test_candle_features test_candle_patterns test_trend_features \
  test_volatility_features test_regime_features test_multiframe_features test_level_features \
  test_external_context_features
```

**Regression result — 8 proposed + 125 prior = 133 passed in 12.420 seconds.** With warnings set to `always`, existing multiframe code and existing tests emitted 18,212 deprecation warnings. The independent witnesses above ran outside that test count. The review used public source and generated synthetic fixtures. Missing authenticated market data and original artifact evidence remain blockers for real admission. This verdict covers only the pinned synthetic patch.
