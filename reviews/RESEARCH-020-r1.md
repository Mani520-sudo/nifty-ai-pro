# RESEARCH-020 revision 1 — chronological development folds and training eligibility

**CHANGES REQUIRED.** The fold planner matched an independent calendar oracle on 562 outer and inner folds. The eligibility ledger matched all 430 expected row decisions on intact synthetic datasets, and all 130 regression tests passed. The blocking defects are at the dataset boundary: the ledger can accept a label that was unavailable under its declared outcome specification, accept a ready label for a missing origin, or admit a malformed predictor/label schema. The first two failures reproduced using existing fingerprints from the approved dataset builder.

## Findings

### 1. A changed deadline or evaluation instant can make a future label eligible

At `research_evaluation.py:169–196`, eligibility reads the horizon from the envelope, tests the endpoint arithmetic and trusts the stored `ready` state. It does not check the ready row against the declared deadline or evaluation instant.

I used the proposed first outer fold, a 1-minute synthetic origin on **January 19, 2024 at 09:16 IST**, and its 09:17 target. The next test session opened on January 23 at 09:15 IST. I built the dataset with a 10:30 deadline and evaluation time, then replaced only its frozen envelope's `outcome_spec` using `dataclasses.replace`. X, labels and every fingerprint remained untouched. For comparison I also rebuilt the same inputs through the public dataset builder under each narrower specification.

| Declared change | Fresh builder's outcome | Fresh ledger | Existing tables with changed spec |
| --- | --- | --- | --- |
| Deadline moved to 09:16, before the 09:17 endpoint | `after_deadline` | `label_unavailable` | **eligible** |
| Evaluation moved to the original decision cutoff, before 09:17 | `target_not_reached` | `label_unavailable` | **eligible** |
| Evaluation one nanosecond before the target version's delayed release, after the endpoint | `outcome_unavailable` | `label_unavailable` | **eligible** |

**Correction and regression gate.** Validate the P2 specification and its relationship to the rows before selection. Require an allowed integral elapsed horizon at the native cadence, valid aware instants and a deadline inside the registered window. Verify each original decision cutoff against the native interval and evaluation instant. For a ready row require an in-window endpoint after the cutoff and by the inclusive deadline, with `target_end <= outcome_available_at <= evaluation_asof`. Then apply the strict test-opening purge. Reject internally inconsistent envelopes. Cover all three rows above, equality at the deadline/as-of, and a release one nanosecond later. This validation needs only information already present in the dataset.

### 2. Same-key ledgers from different inputs can admit a missing origin

At `research_evaluation.py:168–188`, the X and label fingerprints are checked individually. The decision-provenance table that records whether the origin was actually available is never consulted.

I built two legitimate datasets with the same namespace, dates, cadence, cutoffs and outcome spec. In one, the first native bar was missing. Its decisions table recorded `bar_state=unavailable`, P2 recorded `origin_unavailable`, and its eligibility ledger recorded `label_unavailable`. The other dataset included that bar and had a ready label with origin version `b0`. I copied the second dataset's labels **and their genuine stored hash** into the first envelope. Its X, decision provenance and their stored hashes remained as built. The same opportunity became **eligible**, despite its own decision record showing no visible origin. No digest was recomputed in this reproduction.

**Correction and regression gate.** Verify the decisions table's stored fingerprint, alignment, original close and cutoff. For every ready label require a visible current bar and agreement between its `bar_version_id` and the label's `origin_version_id`. Check the ready dependency path's length and endpoint IDs. Test a missing origin and two visible origins with different version IDs under the same key. This rejects a directly observable contradiction. Proving that purported versions came from an authenticated real source remains a separate gate.

### 3. A fresh table fingerprint can accompany invalid predictor or label contents

At `research_evaluation.py:171–198`, the function checks keys and digests but does not enforce the approved predictor allowlist, P2 payload schema or required ready payload. These probes deliberately supplied fresh fingerprints to distinguish semantic validation from stale-hash detection:

- Removing the `target` column, setting a ready row's `target` to missing, or setting its availability before its endpoint each left that row **eligible**. The same label mutations with the *old* digest were rejected.
- Adding the actual outcome `target` to X and updating the X fingerprint produced an **eligible** row. The output ledger contains only state and flag, but it now authorizes selection of a predictor row carrying the answer.
- A constructed label with an unsupported 5,758-minute horizon crossed the weekend and ended one minute before the next test opening. Its elapsed-time arithmetic matched its altered key. It was **eligible** despite lying outside its original session and deadline.

**Correction and regression gate.** Check X against the approved ordered schema and dtypes for the envelope's declared context, and check labels against the P2 columns and dtypes. A ready label must carry finite required values, a valid movement and corresponding binary target, valid dependency IDs and the temporal invariants in finding 1. Test missing target, target leakage into X, missing availability, impossible availability and cross-session horizon with matching content digests. Authenticating arbitrary assertions is outside this function's scope. Detecting these self-inconsistencies requires no signatures or original market data.

## Independent positive and negative controls

**Calendar plan.** I independently enumerated scheduled dates in the public 2022–2024 development calendar from weekdays, explicit closures, special openings and probe exclusions. The oracle did not call the candidate's planner or the repository's calendar/split functions for expected answers. It derived UTC opening ticks using IST's offset and integer seconds. One directed plan and 36 deterministic plans (seed 202012) exercised three or four outer folds, three or four inner folds and embargo lengths from one to four scheduled sessions. All **562 fold checks** matched complete training, test and embargo tuples and first-test-opening nanoseconds. All 37 calibration spans and their embargo tuples matched. Inner train/test sessions stayed inside their outer training sets.

- January 20, 2024, a special Saturday, supplied the one-session embargo before January 23. January 22 was closed. March 2's split session was one date with first test opening at 09:15 IST. November 1's evening opening was 18:00 IST. The May 18 special Saturday was included where in span.
- April 10, 2024, an inspected probe, counted as a complete scheduled embargo session before April 12, while the April 11 holiday did not. The probe was absent from study rows. Plan acceptance depends on the registered schedule, independently of observed rows.
- **34 invalid plans rejected** across insufficient fold counts, incorrect types, non-expanding order, overlap, inner containment violations, insufficient embargo, reversed or ineligible endpoints, closed days, probes, fixed-validation dates and evaluator-held date declarations. Calibration had to follow the final outer test with its own complete-session embargo. Only public calendar dates were used to test scope rejection.

**Eligibility on intact inputs.** I independently reconstructed P2 readiness from the synthetic origin, intervening native slots, releases, target, deadline and evaluation instant. Then I compared target end and latest contributing release to the selected inner or outer test opening using integer nanosecond ticks. On **110 calls / 430 supplied opportunities**, the ledger matched **205 eligible, 185 label unavailable and 40 purged**. Each supplied decision remained present, including missing bars, unavailable labels and partial prefixes. The dataset retained its full window schedule count. A partial input produces a partial ledger, so a caller must separately reconcile missing sessions or opportunities.

Tests covered both 1m and 5m, outer and inner membership, a split-session training window, a fold with an evening test opening, and context disabled, enabled and typed empty. They included late origins, absent target/intervening bars, labels beyond a deadline or evaluation instant, and zero-row datasets. With other inputs fixed, a target release one nanosecond before test open was eligible; equality and one nanosecond after were purged. The native X schemas had 68/71 columns and no label columns. The selection ledger preserved the composite opportunity index and its dtypes, owned its index object, and contained only `training_state` (Python-backed nullable string) and `eligible` (nullable boolean). Recomputed input table fingerprints matched after selection.

An intact P2 horizon stays inside its training session and cannot reach a later embargoed session opening. I separately exercised that defensive endpoint comparison with explicitly malformed cross-window ledgers. Equality with the opening and one minute after it produced `purged_at_test_boundary`; the one-minute-before case exposed finding 3. Altering those endpoints by one nanosecond without changing elapsed horizon failed the exact arithmetic check in all six probes. This distinguishes endpoint arithmetic from the genuine late-release purge exercised by intact data.

**25 rejection controls** covered training on an outer or inner test day, an embargo day, calibration or a generated validation window, bad fold indexes, changed plan contents/version, absent label ledger/spec, count and namespace mismatch, changed horizon, reordered tables, stale hashes, and a ready label with missing availability. Plan reconstruction caught a first-test-opening change of one nanosecond. The findings above concern internally inconsistent inputs that passed these controls.

## Artifacts, commands and scope

I fetched inbox commit `1e00d348284fdb5a9577be16950fa8bf661440a7` and read issue #27, updated 2026-12-05 at 18:08:41 UTC. Its sole fenced diff, normalized from CRLF to LF with its final LF retained, measured **13,646 UTF-8 bytes**. SHA-256 was `edb4a91f713998bd471c9eb7d3843653a024f2960f6a9884ec2f03b616bd19a4`. I ran `git apply --check ../issue.diff` and applied the exact bytes in a disposable detached checkout. The reverse applicability check succeeded. The only working-tree additions were the two proposed files. [Issue and candidate patch](https://github.com/Mani520-sudo/nifty-ai-pro/issues/27) · [Approved dataset review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/c9b1361ddf709b9af9a289633667f187176fc95b/reviews/RESEARCH-019-r2.md)

| Verified object | Git identity |
| --- | --- |
| Research base | `80b937cf39dbffd2efe95efcb94ce7427edcfa11` |
| `research_dataset.py` | `1863417bf8cd3ee3db9b297e3291d0550613335f` |
| `tests/test_research_dataset.py` | `72e5398546b74681c2bb08531fb3bb6fb61eb400` |
| `warehouse_plan.py` | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` |
| `research_outcomes.py` | `cb5ccbaac17c80e060dcc56d94e3c99fa4bf17de` |
| `requirements.lock` | `60ad86b4a02427ba2c27d26e69b9c079164d7caa` |
| RESEARCH-019 r2 report blob | `e2f37f3d66422bce85d0ae0588050b0efaeda8c5` |
| Added `research_evaluation.py` | `0b98fee7802847426d957fdd2e4ec3d16635d420` |
| Added `tests/test_research_evaluation.py` | `345c959f8c9e2f57b44ecc47da0eb486ef0ab913` |

Runtime was Linux 6.18.64 x86_64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. All eleven installed distributions matched the pinned lock. From the patched checkout I ran the full requested suite once:

```sh
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v \
  test_research_evaluation test_research_dataset test_research_multiframe_integration \
  test_research_regime_integration test_research_volatility_integration \
  test_research_trend_integration test_research_shape_integration \
  test_research_outcomes test_research_integration test_candle_features \
  test_candle_patterns test_trend_features test_volatility_features \
  test_regime_features test_multiframe_features test_level_features \
  test_external_context_features
```

**130 passed in 11.838 seconds** (5 proposed and 125 prior), zero failures, errors or skips. With repeated warnings enabled, 17,947 NumPy generic-timedelta deprecations appeared. The inherited multiframe helper emitted 17,940; seven came from existing tests. Neither proposed file originated a warning. The independent drivers ran from the checkout's parent using `PYTHONPATH=audit python calendar20.py` and `PYTHONPATH=audit:audit/tests python <driver>` for `ledger20.py`, `findings.py` and `inconsistent20.py`.

Schedule membership and synthetic label availability do not establish usable coverage, statistical independence, adequate sample size or predictive performance. The review used public code and generated fixtures. Original-artifact verification, authentic release and rights evidence, independent custody, and later preprocessing/model-selection gates remain outstanding. No fitting, real-data admission or source merge was performed.
