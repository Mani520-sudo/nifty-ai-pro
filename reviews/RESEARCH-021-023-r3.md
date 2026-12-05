# RESEARCH-021–023 revision 3 — combined independent review

**Verdict — APPROVE for the exact synthetic candidate** `99a7563755d11ed1cc1b5a5eb9d681ee2b7e4fe1`. I reproduced both revision 2 failures on their original commit. At both supported cadences, revision 3 retained the verified training counts and the completed outcome rows and digests when a later window failed. Incomplete outcomes produced no whole-trial scores. The empty-timezone check distinguished fixed offsets one nanosecond apart. All **159 allowlisted tests passed in 53.805 seconds**. I found no remaining correctness defect in the reviewed scope. [Candidate tree](https://github.com/Mani520-sudo/nifty-ai-pro/tree/99a7563755d11ed1cc1b5a5eb9d681ee2b7e4fe1)

## Disposition of the revision 2 findings

| Reproduction on revision 2 | Independent revision 3 result |
| --- | --- |
| January 19 replay verified 11 eligible out of 12 training decisions. An invalid January 23 evaluation candle caused the failed trial to report eligibility as unknown. | The failed trial retained 12 supplied and 11 eligible. Windows with decisions but no usable bars retained a verified zero. Zero-decision windows retained zero even when an earlier training error prevented their processing. An unverified, nonempty training window retained an unknown count. |
| With January 23 and 24 supplied and a January 23 scoring vintage, all models predicted both days. Six January 23 outcomes, five ready, disappeared when January 24 failed. | The trial retained the six January 23 rows with their exact keys and digest. It marked January 23 completed, January 24 failed, and the trial’s outcomes incomplete. The scores tuple was empty. Failure in the first window produced no outcome table or hash and left the later supplied window unprocessed. |
| Empty time columns with fixed UTC+08 and UTC−06 zones both named CST compared equal as evidence on revision 2. | Revision 3 rejected two same-named fixed offsets even when the represented difference was just 1 ns. Independently constructed equal offsets passed. Empty witnesses contain no observed timestamp or target to compare, so these checks exercised the dtype metadata itself. |

The revision 2 replay used its detached tree. The revision 3 checks used fresh synthetic inputs or independent expected values. [Prior review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/c5481e4f6868e5610f76abcbea324c8eb89624c5/reviews/RESEARCH-021-023-r2.md)

## Training eligibility and progress ownership

I supplied three training windows in reverse order. January 17, 18 and 19 had respectively 8, 9 and 12 decisions, all with timely native bars and a one-native-bar horizon. Their expected eligible counts were 7, 8 and 11. An invalid candle in the first, middle or last chronological window produced the following results at each cadence.

| Failing window | Jan 17 eligible | Jan 18 eligible | Jan 19 eligible |
| --- | ---: | ---: | ---: |
| Jan 17 | unknown | unknown | unknown |
| Jan 18 | 7 | unknown | unknown |
| Jan 19 | 7 | 8 | unknown |
| Later preprocessing fit, transform or evaluation build | 7 | 8 | 11 |

All failed preparations retained supplied counts and made zero model dispatches. Separate valid fixtures with six supplied decisions and no bars, or zero decisions, recorded zero eligible. A zero-decision window after an earlier error also recorded zero. The preprocessing checks included six first/middle/last failure cases and six failures after all eligibility counts were available.

The public `prepare_fold` parameter list, keyword-only arguments and defaults matched revision 2. It allocates a fresh private progress dictionary. The private implementation writes the count after replay and schema/version checks. The selector’s ledger supplies its mask directly. A probe that prohibited reading the supplied progress dictionary produced the same fit, coverage and table hashes as the public entry point at both cadences. Two overlapping trials started with distinct empty dictionaries. On preprocessing failure the experiment copied verified counts back only into the corresponding training-window coverage. [Preprocessing change](https://github.com/Mani520-sudo/nifty-ai-pro/blob/99a7563755d11ed1cc1b5a5eb9d681ee2b7e4fe1/research_preprocess.py#L201-L280) · [Experiment failure handling](https://github.com/Mani520-sudo/nifty-ai-pro/blob/99a7563755d11ed1cc1b5a5eb9d681ee2b7e4fe1/research_experiment.py#L365-L419)

## Partial outcomes, alignment and completeness

An independent oracle checked **28 trials and 66 outcome-window records** across one-minute and five-minute cadence. It derived each expected state and binary target from generated bar closes, release times, decision cutoffs and the scoring vintage. For every completed window it checked the ordered opportunity keys against that window’s prediction index, the nullable column types, ready count, row count and digest. It recomputed the combined or partial table digest and checked that every retained key was unique.

| Case | Observed result |
| --- | --- |
| Failure before any window completed | Failing window marked `failed`, later supplied windows `not_processed`. No outcome artifact, digest or scores. |
| Failure after one or two windows completed | Only completed windows contributed rows. Each had its own digest and the partial table had a verified digest. The trial stayed failed with `outcomes_complete=False` and no scores. |
| Supplied empty window completed before a later failure | A typed zero-row table and its digest survived. The completed window recorded zero rows and zero ready. |
| Scheduled window omitted, or supplied window had no ready labels | Omission was `absent`. A supplied window with decisions and missing bars was `completed` with verified unavailable outcomes and zero ready. Failed, absent and unprocessed windows carried no invented row counts, ready counts or digests. |
| Scoring failure after successful outcome construction | Both completed windows, all 12 outcomes, their per-window and combined digests, and all predictions survived. `outcomes_complete=True` and scores remained empty. |
| No evaluation windows supplied | Both scheduled windows were absent. The successful outcome phase produced a typed empty table and zero supplied opportunities while retaining the scheduled denominator. |

On March 2, the 09:15 and 11:30 split-session openings stayed separate from each other and from March 4. I supplied them in reverse order and moved the scoring vintage across each boundary to induce first-, second- and third-window failures. Each result retained the correct chronological prefix. The scheduled denominator was 480 at one minute and 96 at five minutes, including the regular March 4 session. A completed subset of supplied windows never implied full scheduled coverage.

Two controlled faults tested the alignment guard at each cadence. Reversing only the second window’s returned label rows, or shifting one cutoff key by 1 ns, marked that window failed before publication and preserved the intact first-window artifact. The scoring builder writes to private, trial-local progress and table collections only after the individual window’s alignment and digest checks. The combined table is checked against the prediction index before scoring. [Outcome construction and alignment](https://github.com/Mani520-sudo/nifty-ai-pro/blob/99a7563755d11ed1cc1b5a5eb9d681ee2b7e4fe1/research_experiment.py#L256-L298)

## Timezone identity, snapshot consistency and dispatch

- **Timezone identity.** I used ordinary empty bar, decision and context frames. Fixed timezone objects shared the name CST. Their actual offsets were +3,600,000,000,001 and +3,600,000,000,002 ns, and their negative counterparts. I verified the offsets on the input dtypes. Both orderings, both signs, three frame roles and both cadences gave **24 conflicting pairs rejected**. All **12 independently constructed equal-offset pairs** completed. The implementation uses the dtype and fixed-offset metadata, with the approved integer-nanosecond offset conversion. [Dtype token](https://github.com/Mani520-sudo/nifty-ai-pro/blob/99a7563755d11ed1cc1b5a5eb9d681ee2b7e4fe1/research_experiment.py#L137-L155)
- **Reused witnesses.** Replaying the independent cross-trial checks produced **44 pre-fit conflict rejections and 18 compatible experiments**. They covered OHLC, versions, release ticks, context, signed zero, missing bars, decision ID/cutoff conflicts, Decimal representation, empty frames, compatible prefixes, later scoring vintages and evaluation-to-training reuse. Canonical role and window order held.
- **Ownership and budget.** Four post-capture edit runs changed caller-owned bars, decisions or context after preflight or after prediction. Admitted coverage, preparation hashes, prediction digests, outcomes and scores matched the intact controls. Two prefix-growth cases kept three admitted evaluation decisions and the original 37-row logical budget after the caller grew the prefix to six. A stable one-row overrun was rejected before preparation at both cadences.
- **Dispatch.** At each cadence, errors at the first, second and third model dispatch retained 0, 1 and 2 earlier predictions, respectively. Actual attempted/skipped counts were 1/2, 2/1 and 3/0. Outcome records stayed unprocessed or absent, with no score. Each one-class control counted three model invocations, including two explicit `insufficient_classes` statuses. A model dispatch and an estimator fit are different counts.
- **Fit and scoring isolation.** Observers recorded training label construction, evaluation predictor construction, return of frequency/logistic/histogram predictions, then the evaluation scoring-label build. Neither progress collection supplied a fitting input. The model implementation and its tests matched the reviewed blobs. The previous numerical preprocessing, train-only fitting and paired proper-score evidence therefore carries forward. The experiment emitted no selected winner and its real-training authorization flag remained false. [Prior evidence for unchanged components](https://github.com/Mani520-sudo/nifty-ai-pro/blob/22e0666f6ca5e48bd2ef939429ed03ba3d9d7b77/reviews/RESEARCH-021-023-r1.md)

## Artifact verification and actual execution

| Item | Verified identity |
| --- | --- |
| Review inbox | `639f0f6e1254626789422c899da46ddecdbbec73` |
| Detached candidate and remote candidate branch head | `99a7563755d11ed1cc1b5a5eb9d681ee2b7e4fe1` |
| Candidate tree | `7de58cf471f51e9f6227d9bd9d2985686baf4802` |
| Immediate parent, revision 2 | `6acc7f6e42bfdf07a54dda4018c49d2c8eba4550` |
| Approved ancestor | `b94f2b5d62c25739dde1917613d0fb9a05c5c7ec` |
| Prior review blob | `d06ecc679f0769c3e8bba87d725b24f7ea935d66` |
| Full-index binary diff SHA-256 from approved ancestor | `f4f20b6f20359395d5ac9fd935ee7a22a87191def135a1d5fdb851c1b65f46f4` |
| Full-index binary diff SHA-256 from revision 2 | `60035e94dce8b71c9f36c27a389c327f13629fdf97e0eef1ef73cfdf3fc80f4d` |
| Requirements lock blob | `60ad86b4a02427ba2c27d26e69b9c079164d7caa` |

| Addition relative to approved ancestor | Verified Git blob | Changed from revision 2 |
| --- | --- | --- |
| RESEARCH_021_023_CANDIDATE.md | `d97d4b4cf9c6a64b429c53c89f89d71417226a99` | yes |
| automation/run_research_candidate.sh | `4bd857ec86104f3eefe2b925d8803425db12b3cf` | no |
| research_experiment.py | `d3137fc6956d54b3b3d16aebfae292ddebc9ca9f` | yes |
| research_models.py | `4ba64364b15c0b43da42ea2f10665c48382796b3` | no |
| research_preprocess.py | `27bfb9d9bec78c683d42fb7724224035d4810b4a` | yes |
| tests/test_research_experiment.py | `fe5eb4b71001fee50901fc16e9130bd615e55cdf` | yes |
| tests/test_research_models.py | `96e19b2ef4be8b1b69f3a1c1a5410d906cc9f133` | no |
| tests/test_research_preprocess.py | `bbb440f5c998ee0979f4cdc5a54bc1c68168b045` | no |

On CPython 3.12.14, x86_64, installed distribution metadata matched all 11 lock entries: cloudpickle 3.1.3, joblib 1.6.0, narwhals 2.30.0, numpy 2.5.5, pandas 2.3.3, python-dateutil 4.0.0, pytz 2026.6, scikit-learn 1.9.1, scipy 1.18.1, threadpoolctl 3.8.0 and tzdata 2026.6.

```sh
# Detached candidate checkout, verified locked interpreter on PATH
git diff --raw --no-abbrev b94f2b5 HEAD
git diff --name-only 6acc7f6 HEAD
git diff --binary --full-index --no-renames b94f2b5 HEAD | sha256sum
git diff --binary --full-index --no-renames 6acc7f6 HEAD | sha256sum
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

All six Python files compiled. One allowlisted suite ran **139 approved + 20 candidate = 159 tests**, with 11 experiment, six preprocessing and three model tests among the candidate methods. All passed in **53.805 seconds**. Existing multiframe code and earlier tests emitted deprecation warnings. The owner separately reported 159 tests in 178.283 seconds. Their supplied excerpt omitted the commit, dependency and compiler lines. The identities, lock, compilation and timing above were verified independently.

Focused scratch drivers were separate from the suite count. With `PYTHONPATH=audit:audit/tests` and the same locked interpreter, I ran `python stages.py` and `python empty_dtype.py` against revision 2. I ran `python counts.py`, `python outcomes.py`, `python tzcheck.py`, `python fixed.py`, `python owned.py` and `python attempts.py` against revision 3. The two earlier witness drivers used the renamed private preparation entry point for their pre-fit call counters. The candidate source and candidate tests were unchanged during review.

**Scope of approval.** This review covers synthetic rehearsal with stable ordinary caller frames during initial capture. It establishes neither concurrent-capture safety nor real predictive performance. Historical admission requires original artifacts, release-time evidence, source rights and independent custody. Adequate coverage, calibration, statistical validation and executable option economics remain separate gates. No real-data training or trading is authorized by this review.
