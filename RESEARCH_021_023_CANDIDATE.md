# Candidate RESEARCH-021–023 (not independently approved)

Approved parent: b94f2b5d62c25739dde1917613d0fb9a05c5c7ec (RESEARCH-020 r6).
All additions on this branch are unapproved until one combined independent review.
Use only public source and generated synthetic fixtures. Do not run real training,
acquisition, historical admission, sealed evaluation, trading or deployment.

- 021: common recipe, raw witness fold preprocessing, eligible training rows only.
- 022: fixed smoothed frequency, logistic and histogram gradient baseline fits on synthetic fixtures.
- 023: predeclared bounded fold/model attempts, separate scoring outcomes, descriptive Brier/log loss and coverage. No winner selection, calibration, confidence intervals, actual option economics or authorization.

The rehearsal does not establish predictive performance. This candidate is not the
complete production/economic evaluation pipeline. Real historical admission,
independent custody, original release and rights evidence, calibration, chronological
selection and independent validation, economic risk tests and actual training
authorization are separate gates. All previous restrictions remain.

Run only the explicit synthetic suite below with the existing locked Python.
Compile first, do not edit tests to obtain a pass, and record the commit and output.
No new packages or spending are needed if the environment already matches the lock.

```sh
PYTHONPATH=.:tests python -m py_compile research_preprocess.py research_models.py research_experiment.py tests/test_research_preprocess.py tests/test_research_models.py tests/test_research_experiment.py
PYTHONPATH=.:tests python -W default -m unittest -v test_research_experiment test_research_models test_research_preprocess test_research_evaluation test_research_dataset test_research_multiframe_integration test_research_regime_integration test_research_volatility_integration test_research_trend_integration test_research_shape_integration test_research_outcomes test_research_integration test_candle_features test_candle_patterns test_trend_features test_volatility_features test_regime_features test_multiframe_features test_level_features test_external_context_features
```

Revision 3: expected 159 test methods (139 approved + 20 candidate). Actual result not yet verified. Revision 2 passed 156 tests locally and independently but was rejected for two intermediate-evidence retention defects. Revision 3 preserves verified per-window training eligibility on later failure, outcome window progress and partial outcome tables/digests, and distinguishes empty fixed-offset dtype metadata. Whole-trial scores require complete supplied-window outcome processing. Completeness does not imply full scheduled coverage. Preflight capture requires stable ordinary caller frames; reused bars/context fixed, decision prefixes may vary. No actual market training.
