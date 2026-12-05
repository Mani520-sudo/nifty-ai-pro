# RESEARCH-021–023 revision 1 — combined independent review

**Verdict — CHANGES REQUIRED** for synthetic candidate `93f344667cb5f03ea1556aafdaf626b5fe987883`. All 153 allowlisted tests passed. On stable inputs, both estimators fitted only eligible training rows, evaluation labels were built after prediction, and the independent score calculations agreed. The combined experiment nevertheless accepted opposite targets for the same opportunities under one snapshot and scoring vintage. Failed trials also lost known coverage. Both defects reproduced at the one-minute and five-minute cadences through `run_experiment`. [Exact candidate](https://github.com/Mani520-sudo/nifty-ai-pro/tree/93f344667cb5f03ea1556aafdaf626b5fe987883)

## 1. Completed trials disagree about what happened to the same opportunity

**Impact.** Five identical evaluation keys, with the same immutable native bar IDs, decision cutoffs, recipe, horizon and scoring instant, received five up targets in one fold and five down targets in another. Both trials completed. The same frequency predictions received Brier scores of 0.28994082840236685 and 0.21301775147928997. This makes the folds’ scores incomparable as evidence from one declared history.

**Reproduction.** Use the candidate’s `trial(minutes, inner=0)` fixture. Inner fold 0 under outer folds 0 and 1 has the same January 8 evaluation window. Leave the first trial intact. For the second, reverse the six OHLC rows together while retaining all timestamps, releases, decision IDs, version IDs and the original trial vintages. This uses ordinary, stationary DataFrames, with no mutation during the run. The following is a minimal reproduction from the candidate checkout with `PYTHONPATH=.:tests`.

```python
from dataclasses import replace
from test_research_experiment import trial, run, MODELS

for minutes in (1, 5):
    first = trial(minutes, inner=0)
    window = first.evaluation[0]
    bars = window.bars.copy()
    for column in ("open", "high", "low", "close"):
        bars[column] = window.bars[column].to_numpy()[::-1]
    second = replace(first, outer_index=1, evaluation=(replace(window, bars=bars),))
    a, b = run((second, first), minutes, models=(MODELS[0],)).results
    assert a.status == b.status == "completed"
    assert a.score_asof == b.score_asof and a.outcomes.index.identical(b.outcomes.index)
    assert a.outcomes.target.dropna().tolist() == [1] * 5
    assert b.outcomes.target.dropna().tolist() == [0] * 5
```

The defect also crosses roles in an expanding plan. I used January 23 as outer fold 0’s test window and later as outer fold 1’s training window. The five keys previously scored as up became five down training targets with the same bar IDs. An intact control that reused the same history under both outer folds produced identical outcomes.

**Cause and correction.** Preflight validates each trial’s window map independently. Its cross-trial uniqueness check covers fold IDs only. The approved replay verifies each individual build against its own witnesses, so both incompatible builds can pass. Bind reuse of the same snapshot, source, instrument, cadence and window to consistent raw evidence across roles. Allow partial prefixes and later visibility when their overlapping evidence agrees. Give genuinely different synthetic scenarios distinct identities. Regression tests should cover both role combinations above and legitimate repeated windows. This check needs no external source authentication. [research_experiment.py, lines 97–137](https://github.com/Mani520-sudo/nifty-ai-pro/blob/93f344667cb5f03ea1556aafdaf626b5fe987883/research_experiment.py#L97-L137)

## 2. The experiment can score or count different inputs from those it admitted

**Impact.** The public API accepts mutable raw frames. Preflight counts them once, prediction reads them later, and scoring rereads them after prediction. The scoring join compares opportunity keys. Those keys do not identify the values, version history or releases used to build the predictors.

I used two deterministic in-memory hooks to simulate a caller modifying a frame between stages. Both checks passed through the public experiment call, with the candidate source and tests unchanged on disk. These results require interstage mutation. Finding 1 requires none.

| Mutation point | Independent observation at both cadences |
| --- | --- |
| After the genuine prediction call returned, before labels were built, reverse the six evaluation OHLC rows in the caller’s frame | All three probability digests exactly matched the intact run. All five ready targets changed from up to down. The experiment returned `completed` and scored the old predictions against the changed history. |
| After genuine preflight returned, extend an evaluation decision prefix from three to six by appending the original valid rows | With `Budget(1, 3, 33, 2)`, preflight counted 24 training rows, six evaluation bars and three evaluation decisions. The run then consumed 36 logical input rows and reported six supplied opportunities, `input_rows=33`, and `completed`. |

**Correction and regression.** Capture the admitted witness contents once and use that same captured input for budget accounting, prediction and later label construction. Another valid design detects changes before consuming the altered inputs and fails the trial explicitly. Keep evaluation outcome construction after prediction. Exercise both mutation points, including a same-key edit that leaves the input row count unchanged. [Budget counting](https://github.com/Mani520-sudo/nifty-ai-pro/blob/93f344667cb5f03ea1556aafdaf626b5fe987883/research_experiment.py#L122-L137) · [Scoring and alignment](https://github.com/Mani520-sudo/nifty-ai-pro/blob/93f344667cb5f03ea1556aafdaf626b5fe987883/research_experiment.py#L140-L161)

## 3. Failed trials lose supplied coverage and actual model-attempt information

**Impact.** Two different inputs produced *equal complete Experiment objects* even though one had six supplied evaluation decisions and the other had zero. An audit of those outputs cannot recover how many opportunities the failed fold contributed.

I supplied one January 19 training window with zero decisions and one January 23 evaluation window. I held the recipe, vintages, model list and planned folds fixed. In run A there were zero training bars, six evaluation bars and six evaluation decisions. In run B there were six training bars, six evaluation bars and zero evaluation decisions. Both had 12 logical input rows and two windows. Each returned the same `failed` result with `predictions=None`, `outcomes=None`, empty scores and the error `no eligible synthetic training opportunities`. Both reserved three model slots. An observer on the model dispatch counted **zero** attempts in both. The expected evaluation denominator was 750 at one minute and 150 at five minutes. The run knew those schedules and the supplied decision counts before fitting.

A separate scoring-vintage failure occurred after all three prediction results existed. In that case the trial retained the predictions and failure reason. The per-model score tuple was empty. A one-class training fixture, by comparison, explicitly retained each ineligible estimator’s status and every evaluation index. The reservation cap itself was correct on stable inputs. The public description that every requested model is attempted once is inaccurate for preprocessing failures.

**Correction and regression.** Preserve per-trial, per-window scheduled and supplied counts before preprocessing can fail. Keep later quantities explicitly unknown until computed. Distinguish reserved, attempted and skipped models, along with the stage and reason for failure. Check that runs A and B retain their different denominators and that a post-prediction scoring failure retains evidence of the attempts already made. [TrialResult](https://github.com/Mani520-sudo/nifty-ai-pro/blob/93f344667cb5f03ea1556aafdaf626b5fe987883/research_experiment.py#L57-L68) · [Trial execution and failure path](https://github.com/Mani520-sudo/nifty-ai-pro/blob/93f344667cb5f03ea1556aafdaf626b5fe987883/research_experiment.py#L202-L239)

## Independent positive and negative controls

| Area | Evidence from the exact candidate |
| --- | --- |
| Chronology, recipe and fit | Exercised both cadences, outer and inner roles, and context enabled/disabled. A training target released exactly at the next test opening was purged. Its own unavailable origin was excluded. The 15-row prefix retained all 15 ledger entries and supplied the 12 independently expected binary targets for fitting. Reversing trial order preserved canonical fold order. Fourteen separate role/recipe rejection probes across both cadences covered embargo or calibration windows in the wrong role, duplicate windows, incompatible source/lookback/horizon, and a non-synthetic snapshot. |
| Frozen transformation | Five numerical/category cases covered maximum positive and negative binary64 values, an even median across opposite signs, minimum subnormals, all missing, and an odd median. Independent rational medians and scales matched the transformed values. Missing and unseen strings had distinct indicators, and nullable false/missing booleans remained distinguishable. The transformed names mapped back exactly to the approved predictors for each context mode. Identity remained in the index and outcomes remained separate. |
| Future and scoring-vintage invariance | Changing only the final future evaluation price flipped its predecessor’s target while leaving the fit, training matrix and all three models’ predictions through that predecessor unchanged. Moving the scoring vintage from one nanosecond before a delayed release to equality added one ready label and preserved every model’s probability digest. These were separate runs with stable witnesses. |
| Fit and prediction order | Runtime observers compared the arrays supplied to both scikit-learn estimators with the eligible training arrays. They were equal. Training labels were built first, evaluation predictors were built without outcomes, and frequency, logistic and histogram predictions all returned before the scoring build read evaluation labels. On stable input, repeated fixed-seed predictions matched. The mandatory Laplace baseline equalled `(up + 1) / (eligible + 2)`. |
| Successful-trial denominators | Eight principal cadence/role/context combinations and eight split/empty-window variants contributed 40 completed experiment trials including the future/vintage variants, or 120 model score records. Each count was checked independently. On March 2, the 45-minute and 60-minute windows were separate, followed by the March 4 window of 375 minutes. A present zero-decision window, absent window and three-decision prefix remained distinguishable. Empty evaluations retained their scheduled counts and yielded no scores. |
| Proper scores and comparison | Recomputed Brier with exact rational squared differences and log loss with the declared clipping at `1e-15`. Each candidate’s frequency comparison used the identical ready-and-predicted subset. A directed score-table test with missing probabilities and endpoint probabilities 0/1 distinguished the three-row paired comparison from the five-row baseline score. A reordered prediction table with a fresh digest failed alignment. Scores remained descriptive and no winner was emitted. |
| Budget and failure handling | Two ordinary trials exactly filled limits of two trials, six reserved attempts, 72 witness rows and four windows. All 11 targeted preflight rejections occurred before prediction, including each cap exceeded by one, duplicate folds and invalid role or vintage order. Injected convergence, value and floating-point failures caused one logistic attempt, missing probabilities and no paired score, while the other models scored normally. The one-class and empty-evaluation cases also passed. Budget units count logical rows and window uses, including reuse across trials. They do not measure bytes or processor time. |

## Provenance, commands and regression

The fetched review inbox was `38781e13530ee2e15e05fbd71f041e260505db28`. I verified the remote candidate branch head and used a detached checkout. The approved comparison base `b94f2b5d62c25739dde1917613d0fb9a05c5c7ec` is an ancestor four candidate commits back. The tip’s immediate parent is `6e78155c5432ffc9b41390c5f11ac4a12e05d221`. The candidate tree is `6d670088613310292841fcc3a82d2eb475818091`. The full-index binary Git diff from the approved base has SHA-256 `8325abf8337546dc1142ab31a1d86304c92d72685acad05e26fa50b0ddfb8c14`. It contains exactly the eight additions below. The calendar, dataset builder and replay gate are unchanged. [Approved RESEARCH-020 r6 evidence](https://github.com/Mani520-sudo/nifty-ai-pro/blob/ac5a420501748bcbcdb50b6e8c5920d4b7de11f7/reviews/RESEARCH-020-r6.md)

| Addition | Verified Git blob |
| --- | --- |
| research_preprocess.py | `b9769aad50ab629ce57143bcea8e6ba49fbfcffa` |
| tests/test_research_preprocess.py | `bbb440f5c998ee0979f4cdc5a54bc1c68168b045` |
| research_models.py | `4ba64364b15c0b43da42ea2f10665c48382796b3` |
| tests/test_research_models.py | `96e19b2ef4be8b1b69f3a1c1a5410d906cc9f133` |
| research_experiment.py | `41c52c8d3bb2c5c70bbb632cae8100e06a4aedc0` |
| tests/test_research_experiment.py | `a6e95f2b65b43d4ee8c29b96e79534a07c389cce` |
| RESEARCH_021_023_CANDIDATE.md | `2a4dc532fe39ec623c33f401bf7fab21b8704654` |
| automation/run_research_candidate.sh | `4bd857ec86104f3eefe2b925d8803425db12b3cf` |

The unchanged requirements lock blob was `60ad86b4a02427ba2c27d26e69b9c079164d7caa`. On CPython 3.12.14, installed distribution metadata matched all 11 entries: cloudpickle 3.1.3, joblib 1.6.0, narwhals 2.30.0, numpy 2.5.5, pandas 2.3.3, python-dateutil 4.0.0, pytz 2026.6, scikit-learn 1.9.1, scipy 1.18.1, threadpoolctl 3.8.0 and tzdata 2026.6.

```sh
git diff --raw --no-abbrev b94f2b5d62c25739dde1917613d0fb9a05c5c7ec HEAD
git diff --binary --full-index --no-renames b94f2b5d62c25739dde1917613d0fb9a05c5c7ec HEAD | sha256sum
bash -n automation/run_research_candidate.sh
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

All six files compiled. **One independent allowlisted suite run passed 153/153 in 35.043 seconds**: 139 prior, six preprocessing, three model and five experiment tests. The suite emitted deprecation warnings from existing multiframe code and prior tests. The focused review drivers ran separately from this count, from disposable scratch files with `PYTHONPATH=audit:audit/tests python checks.py`, `python seams.py` and `python limits.py` under the same import path and locked interpreter.

The owner separately reported 153 tests in 174.953 seconds and a completion marker. Their excerpt omitted the commit, compiler output and lock verification. I inspected the Mint-specific runner and checked shell syntax. It checks the fetched branch against the requested SHA, archives the tree, configures a Bubblewrap test environment, checks the lock, compiles and runs a fixed module allowlist. Host-specific isolation was outside this review’s execution evidence. [Runner](https://github.com/Mani520-sudo/nifty-ai-pro/blob/93f344667cb5f03ea1556aafdaf626b5fe987883/automation/run_research_candidate.sh)

**Scope.** The three-stage code supports synthetic rehearsal. The trials expose descriptive probabilities and scores, preserve an explicit real-training authorization flag of false, and perform no implicit model promotion. This review used public source and generated fixtures. Real-data admission still requires original artifacts, authenticated historical release and rights, independent custody and sufficient coverage. Calibration, statistical validation, executable option economics and authorization remain separate gates. These results provide no estimate of real predictive performance.
