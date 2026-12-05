# NIFTY AI PRO — CTS Codex review inbox

Always fetch the latest instructions before a new review. Review only the current task and exact pinned revision. This branch holds instructions only; no continuous polling or background work requested.

## Current task: RESEARCH-011, revision 2

Independent review of the first opt-in synthetic point-in-time feature integration adapter (P1), following the approved RESEARCH-010 readiness audit.

- Exact complete patch: https://github.com/Mani520-sudo/nifty-ai-pro/issues/18
- Prior audit: https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-010-r1.md
- Research base: `30a2e1b9d6c95339b6d071e7bceae05f81c0a945`
- candle_features.py: `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`
- level_features.py: `768cafc32b941ac426ebc6330446fef266473ed4`
- external_context_features.py: `89d5d0827cc9c471ecf23c1e3a38778beedfd5c0`
- warehouse_plan.py: `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1`
- pilot_sessions.py: `e78cbfa2cb5aab34b0ae641ec7eca3d54e3d30cb`

## Revision 2 targeted corrections

Read the revision 1 independent findings: https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-011-r1.md. The replacement patch retains the exact pinned base and feature/availability calculations. Strict require_text validation now covers partition, normalization, release_basis and window_open before comparisons, and the decision metadata frame receives an independent deep index copy. Verify the original masked-scalar and one-element mutable-array reproductions for all four fields are rejected with ValueError, including typed empty decision prefixes. Probe additional non-scalar or missing values, NumPy string scalars, exact enums and valid Python strings. Verify both directions of output index renaming, reset_index key identity and original label preservation on populated and empty outputs. Compare changes against revision 1, rerun the independent reconstruction, causal X and metadata prefix/append/perturbation checks and synthetic benchmarks, run all ten new plus 67 prior methods, and report actual evidence. No other implementation changes intended. Author has not executed revision 2 tests.

## Scope

Public source and generated synthetic fixtures only in a disposable detached checkout. Respect access restrictions. No credentials, confidential data, broker calls, acquisition, recorder activation, real data, private approvals, sealed holdout, fitting, expenditure, live signals, source commits or merges. Do not edit the proposed patch. The original model CLI and warehouse path remain unchanged. Outcome labels are a separate P2 task; this patch must contain none.

## Review procedure

1. Verify the exact base and all dependency blobs. Extract the single fenced UTF-8 diff in issue #18, normalize CRLF to LF, retain final LF, record byte length and SHA-256; git apply --check and apply unmodified. Confirm only research_integration.py and tests/test_research_integration.py are added.
2. Independently reconstruct the scheduled grid for ordinary and exceptional split windows. Compare every candidate X cell and decision metadata against a simple independent per-decision oracle selecting current and every required prior native version by exact cutoff. Probe 1m/5m, warmup, absent and late bars, equality and one-ns lateness, delayed recovery, no gap compression or future price use. Reject repeated versions, invalid grid, unknown windows, probes, embargo, sealed/CAS/out-of-range dates and wrong partition. Verify one-window/fold/source/fixture scope, explicit prefix and original index retention, empty inputs, stable unique decision/version identities, no silent normalization.
3. Exercise optional context independently: permitted event window, no pre-roll, revisions and release delays, stale and not-yet-available, signed zero, source shuffling, disabled vs enabled empty context, mixed timestamp resolutions and zones. Context can be ready while the price block is unavailable; that is not a training eligibility claim. Check source version IDs and states are metadata only, no source position or future label in X. Audit synthetic lineage assertions as declared fixture metadata, not authentication of real data.
4. Verify valid-prefix invariance of BOTH X and decision metadata across all cuts of generated paths, future appends, later releases, valid price changes, previously absent bars appended with releases after the cutoff, and context revisions. Distinguish absent versus unreleased only when actually observable: the adapter intentionally combines these into as-of unavailable states, avoiding hindsight metadata. Identify any remaining leakage from future dependency selection or retrospective presence. Distinguish whole-batch rejection for invalid future input.
5. Inspect all tests for scope. Run ten new proposed methods and 67 prior candidate methods on pinned CPython 3.12.14 / pandas 2.3.3 / NumPy 2.5.5 if available, reporting actual environment, commands, counts, errors and warnings. Use independent test cases beyond proposed fixtures, especially numeric dtype/precision and output masks, exact mixed-resolution timestamps, invalid schemas/metadata, optional context validation, repeated labels and no mutation. No model fitting. Do not repair the separately missing warehouse lock or frozen fee artifacts in this review.
6. Benchmark synthetic 75/375 scheduled opportunities across several lookbacks, late/missing inputs, with/without context. Report actual times and memory measurement conditions; note repeated per-window helper calls and O(D*L) work; no production latency claims. Verify no changes to active baseline, existing helpers, admission or risk code. Return exact blockers and narrow next correction if needed.

## Publication

Save the complete report at `reviews/RESEARCH-011-r2.md` on branch `review/cts-results` using authorized GitHub write access. Commit only Markdown review, preserve previous reports, verify the remote file, and return link and commit SHA. If publication is unavailable or restricted, return report in chat instead.

Provide exact APPROVE / CHANGES REQUIRED / BLOCKED, verified artifacts and digest, actual tests, independent reconstruction and causal metadata checks, benchmark conditions, warnings and limitations. Author has not executed the proposed tests. Approval covers synthetic P1 only. Full Mint acceptance, source rights and real-data admission, warehouse reproducibility, training, calibration and profitability remain separate blocked or pending gates.
