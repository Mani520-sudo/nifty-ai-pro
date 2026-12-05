# RESEARCH-021–023 revision 2 — combined independent review

**Verdict — CHANGES REQUIRED** for candidate `6acc7f6e42bfdf07a54dda4018c49d2c8eba4550`. The independent suite passed **156/156**. Revision 2 fixed the original contradictory-target and caller-mutation reproductions. It also correctly recorded the scheduled and supplied counts and the actual model dispatches in the original failed-trial examples. Two ordinary failure paths still discard evidence that was already computed. Both reproduced at one-minute and five-minute cadence. [Exact candidate](https://github.com/Mani520-sudo/nifty-ai-pro/tree/6acc7f6e42bfdf07a54dda4018c49d2c8eba4550)

## 1. A preprocessing failure discards verified training eligibility

The January 19 synthetic training window supplied 12 decisions. Its replayed eligibility ledger had **11 eligible**. I changed only the first January 23 evaluation candle’s low to 10,000, above its high. Training and preprocessing fit completed before evaluation feature construction rejected the candle. The failed trial correctly recorded 12 supplied training decisions, the preprocessing failure and zero dispatches. Its coverage nevertheless reported **eligible = None** for January 19. An observer on the genuine eligibility function confirmed the 12/11 counts before the failure. The intact evaluation-window control returned 12/11 for the same training input.

This also loses an exact zero on valid inputs. With no training bars and all 12 scheduled-prefix decisions supplied, the run returned `no eligible synthetic training opportunities` and zero attempts, but stored `eligible=None`. Even a supplied training window with zero decisions retained an unknown eligible count. An absent training window already records zero.

**Cause.** Preflight sets eligibility to unknown for every present window. Preprocessing then computes and stores each actual count locally. The experiment replaces its preflight coverage only when the *entire* preparation call returns. An error in a later window discards earlier completed counts. [Preflight and trial execution](https://github.com/Mani520-sudo/nifty-ai-pro/blob/6acc7f6e42bfdf07a54dda4018c49d2c8eba4550/research_experiment.py#L194-L225) · [Eligibility and subsequent evaluation build](https://github.com/Mani520-sudo/nifty-ai-pro/blob/6acc7f6e42bfdf07a54dda4018c49d2c8eba4550/research_preprocess.py#L253-L288)

**Correction and regression.** Retain each verified training-window count when its replay completes. Keep eligibility unknown for windows whose eligibility check failed or never ran. Record zero for a verified all-ineligible window or a zero-decision window. Check both the 12/11 case with a later evaluation error and the 12/0 case with no bars. The trial should remain failed, with no model dispatch.

## 2. A later evaluation-window failure erases completed outcomes from an earlier window

I supplied January 23 and 24 evaluation windows, each with six decisions, in reverse input order. Canonical processing began with January 23. The score vintage was January 23 at 15:30 IST. All three models returned predictions for all 12 opportunities. The outcome builder then successfully produced **six January 23 rows**: five ready up targets and one unavailable target. The January 24 build correctly rejected a vintage preceding that day’s decision cutoffs. The failed result retained all three predictions and the scheduled/supplied coverage, but exposed **`outcomes=None` and `outcome_hash=None`**. A read-only observer on the genuine builder recorded the completed first-window rows. The one-window control also produced them.

**Cause.** The helper holds completed window tables in a local list until every window succeeds. Its caller receives the combined table only on a successful return. A first-window failure and a later failure both yield an absent outcome artifact, even though different evidence exists. A failure at the subsequent scoring stage, by contrast, correctly retains the full outcome table and digest. [Window outcome construction](https://github.com/Mani520-sudo/nifty-ai-pro/blob/6acc7f6e42bfdf07a54dda4018c49d2c8eba4550/research_experiment.py#L232-L253) · [Failure recording](https://github.com/Mani520-sudo/nifty-ai-pro/blob/6acc7f6e42bfdf07a54dda4018c49d2c8eba4550/research_experiment.py#L338-L353)

**Correction and regression.** Preserve completed window outcomes with their opportunity keys and an explicit completeness indicator. Mark the failing window and later unprocessed windows separately. Keep whole-trial scores unavailable when required outcomes are incomplete. Test failure in the first and second windows, plus a scoring failure after complete outcome construction. The latter should continue to retain the full digest.

### Minimal public-API reproductions

Run from the pinned checkout with its locked interpreter and `PYTHONPATH=.:tests`. These use generated fixtures and require no fault injection.

```python
from dataclasses import replace
from test_research_experiment import run, trial
from test_research_preprocess import window

for minutes in (1, 5):
    t = trial(minutes)
    first = t.evaluation[0]
    bad_bars = first.bars.copy()
    bad_bars.loc[0, "low"] = 10_000
    bad_window = replace(first, bars=bad_bars)
    control = run((t,), minutes).results[0]
    bad = run((replace(t, evaluation=(bad_window,)),), minutes).results[0]
    def training_counts(result):
        return [(w.supplied, w.eligible) for w in result.coverage
                if w.role == "train" and w.present]
    assert training_counts(control) == [(12, 11)]
    assert bad.failure_stage == "preprocessing"
    assert training_counts(bad) == [(12, None)]

    later = window("01-24", minutes)
    partial = run((replace(t, evaluation=(later, first)),), minutes).results[0]
    assert len(control.outcomes) == 6 and control.outcomes.target.count() == 5
    assert partial.failure_stage == "outcomes"
    assert len(partial.predictions.predictions[0].probabilities) == 12
    assert partial.outcomes is None and partial.outcome_hash is None
```

## Retest of all three revision 1 defects

I replayed the original focused drivers on the rejected revision and tested the fixes separately on revision 2. The prior report blob matched the inbox pin, `3156bab71ea1fa86d3c753404ee9e5448b9aafb5`. [Revision 1 report](https://github.com/Mani520-sudo/nifty-ai-pro/blob/22e0666f6ca5e48bd2ef939429ed03ba3d9d7b77/reviews/RESEARCH-021-023-r1.md)

| Prior defect | Reproduction on revision 1 | Result on revision 2 |
| --- | --- | --- |
| Reused evidence contradicts itself | Five identical opportunity keys had opposite ready targets in two inner folds. The same flip occurred between an outer test window and later training. | Both conflicts were rejected before preprocessing. Identical histories completed. Compatible decision prefixes and later visibility of a fixed release remained usable. |
| Caller edits change scoring or bypass the logical row limit | Reversing caller OHLC after prediction flipped five labels while preserving the original probability digests. Appending three decisions after preflight consumed 36 rows under a cap of 33. | Ordinary post-capture frame changes preserved the admitted outcomes, scores, coverage, preparation hashes and all three probability digests. The allowlisted regression exercised the original 33-row case. The independent context-enabled version retained its exact 37-row count and three evaluation decisions after the caller grew its prefix to six. |
| Failed trials lose their denominators and dispatch history | Zero versus six supplied evaluation decisions yielded equal experiment records. Both runs reserved three slots and made zero dispatches. | Both now retained separate supplied counts and full scheduled denominators of 750 or 150, according to cadence. Both correctly recorded three reserved, zero attempted and three skipped. Findings 1 and 2 concern evidence completed *within* a later-failing stage. |

## Targeted independent evidence

**Fixed witnesses.** Across both cadences, **44 conflicting combinations** were rejected before preprocessing and **18 compatible experiments** completed. The controls varied each OHLC field, bar ID, close/release tick, context value (including signed zero), observation/release tick and context version, and decision ID, close and cutoff. They also exercised bar/context removal, empty tables, numeric dtype changes and different represented exponents for equal Decimal prices. A short or empty prefix between two longer prefixes did not conceal a conflict. Valid 0/3/6 decision extensions worked in three input orders. Permuting columns or relabelling the positional input index did not change outcomes. Reusing fixed empty bars or empty context worked. On unchanged raw evidence, moving the scoring vintage by one nanosecond to the delayed release added one ready label while the probability digest stayed identical. Reuse across expanding outer test and training roles retained the same labels.

**Empty dtype limitation.** The evidence comparison stores `repr(dtype)`. Two valid, empty timezone-aware bar tables used fixed zones both named CST, at UTC+08 and UTC−06. Their pandas dtypes compared unequal but both rendered as `datetime64[ns, CST]`. Their evidence tokens compared equal and both trials completed, with zero ready labels. No observed timestamp or target differed in this probe. The representation therefore cannot substantiate an exact dtype-identity claim for empty witnesses. If exact typed identity is required, compare structural timezone metadata and cover the empty case. [Evidence representation](https://github.com/Mani520-sudo/nifty-ai-pro/blob/6acc7f6e42bfdf07a54dda4018c49d2c8eba4550/research_experiment.py#L118-L133)

**Ownership and accounting.** At each cadence I edited caller-owned training and evaluation frames after genuine preflight and, separately, at entry to outcome construction after prediction. Edits reversed OHLC, changed a release and a categorical version ID, updated/removed context rows, changed/dropped decisions and changed axis metadata. All four runs matched their intact controls. Both prefix-growth cases stayed within the captured budget. A stable input exceeding its limit by one row failed before preparation at both cadences. These checks cover ordinary pandas frames and ordinary edits after capture. The documented contract requires a stable caller during initial capture. No adversarial object or concurrent-capture guarantee was tested.

**Dispatch and stage boundaries.** At each cadence, controlled exceptions at the first, second and third model dispatch produced attempted/skipped counts of 1/2, 2/1 and 3/0 respectively. Earlier predictions survived and the failing dispatch had its own status. A one-class fold recorded three dispatches and two `insufficient_classes` results. A real first-window vintage failure retained predictions, with outcomes unknown. Injecting a scoring failure after a complete build preserved the outcome table, its verified digest and prepared coverage, and returned no scores. A failed inner trial followed by a successful outer trial retained canonical order and aggregate totals of six reservations, three dispatches and three skips. Direct observers on the normal path recorded training labels, evaluation predictors, frequency/logistic/histogram predictions, then evaluation scoring labels in that order. No winner was selected and real-training authorization remained false. The unchanged fitting, transformation and score calculations retain the prior independent positive evidence.

## Exact artifacts and execution

| Item | Independently verified identity |
| --- | --- |
| Review inbox commit | `2c98b3e6a227efd12d8e4c4c10d4f375156826f5` |
| Candidate and remote candidate branch head | `6acc7f6e42bfdf07a54dda4018c49d2c8eba4550` |
| Candidate tree | `84cfdea3d1cc917ef3e9dc5b8765c3c5a0b756ec` |
| Immediate parent, rejected revision 1 | `93f344667cb5f03ea1556aafdaf626b5fe987883` |
| Approved ancestor | `b94f2b5d62c25739dde1917613d0fb9a05c5c7ec` |
| Full-index binary diff SHA-256, approved base to candidate | `77fc4177cc3e4485d1747aeb45846476c1afb5dd0a610b7fd24024810c6be1a2` |
| Full-index binary diff SHA-256, revision 1 to revision 2 | `c16215f1c91c5a2d00b9aced87180d0faf240d645046b90832d28f141c3950b7` |
| Unchanged requirements.lock blob | `60ad86b4a02427ba2c27d26e69b9c079164d7caa` |

| Addition relative to approved base | Verified blob | Relative to revision 1 |
| --- | --- | --- |
| RESEARCH_021_023_CANDIDATE.md | `d14a8207159a5aac50d025e88e6a9235d5ce82da` | changed |
| automation/run_research_candidate.sh | `4bd857ec86104f3eefe2b925d8803425db12b3cf` | unchanged |
| research_experiment.py | `d098649b708d29259d632137b510b17b21cb5c30` | changed |
| research_models.py | `4ba64364b15c0b43da42ea2f10665c48382796b3` | unchanged |
| research_preprocess.py | `b9769aad50ab629ce57143bcea8e6ba49fbfcffa` | unchanged |
| tests/test_research_experiment.py | `d61103a6c4e952ddc880dff3222b12d4155d6e04` | changed |
| tests/test_research_models.py | `96e19b2ef4be8b1b69f3a1c1a5410d906cc9f133` | unchanged |
| tests/test_research_preprocess.py | `bbb440f5c998ee0979f4cdc5a54bc1c68168b045` | unchanged |

I used a disposable detached candidate checkout. Exactly eight files were added against the approved base and three changed against revision 1. On CPython 3.12.14, x86_64, metadata matched all 11 locked versions: cloudpickle 3.1.3, joblib 1.6.0, narwhals 2.30.0, numpy 2.5.5, pandas 2.3.3, python-dateutil 4.0.0, pytz 2026.6, scikit-learn 1.9.1, scipy 1.18.1, threadpoolctl 3.8.0 and tzdata 2026.6.

```sh
# In the detached candidate checkout, using the verified locked interpreter
git diff --raw --no-abbrev b94f2b5 HEAD
git diff --raw --no-abbrev 93f3446 HEAD
git diff --binary --full-index --no-renames b94f2b5 HEAD | sha256sum
git diff --binary --full-index --no-renames 93f3446 HEAD | sha256sum
export PYTHONPATH=.:tests OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -m py_compile research_preprocess.py research_models.py research_experiment.py \
  tests/test_research_preprocess.py tests/test_research_models.py tests/test_research_experiment.py
python -W default -m unittest -v test_research_experiment test_research_models \
  test_research_preprocess test_research_evaluation test_research_dataset \
  test_research_multiframe_integration test_research_regime_integration \
  test_research_volatility_integration test_research_trend_integration \
  test_research_shape_integration test_research_outcomes test_research_integration \
  test_candle_features test_candle_patterns test_trend_features test_volatility_features \
  test_regime_features test_multiframe_features test_level_features test_external_context_features
```

All six Python files compiled. **One allowlisted run passed 156 tests in 43.459 seconds**: 139 previously approved, six preprocessing, three model and eight experiment tests. The log contains deprecation warnings from existing multiframe code and prior tests. Independent scratch drivers ran separately with the appropriate checkout on `PYTHONPATH=audit:audit/tests`: `seams.py` and `limits.py` on revision 1, and `fixed.py`, `owned.py`, `stages.py` and `empty_dtype.py` on revision 2. Candidate code and tests remained unchanged.

The owner separately reported 156 tests in 159.981 seconds and a completion marker. The supplied excerpt omitted the candidate identity, dependency checks and compiler lines. The identities, lock, compilation and results above are from the independent review host.

**Scope.** This verdict applies to the exact synthetic rehearsal candidate. The review used public source and generated fixtures. Original historical artifacts, authenticated release timing and rights, independent custody, adequate coverage, calibration, statistical validation and executable option economics remain separate gates. The rehearsal supplies no evidence of real predictive performance or authority to train on historical data or trade.
