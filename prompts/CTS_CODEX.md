# NIFTY AI PRO — combined independent review inbox

## HOLD — RESEARCH-021–023 revision 2, local verification pending

Revision 1 independently rejected despite 153/153 tests: https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-021-023-r1.md
Revision 2 candidate: https://github.com/Mani520-sudo/nifty-ai-pro/tree/6acc7f6e42bfdf07a54dda4018c49d2c8eba4550
Approved parent remains `b94f2b5d62c25739dde1917613d0fb9a05c5c7ec`. The candidate is not approved. Do not execute premium review until local test results are available and owner releases HOLD.

Changes from revision 1: experiment preflight captures ordinary raw witness frames once, checks repeated market evidence across trial roles and vintages, permits compatible decision prefixes with identical raw bars/context, and preserves per-window scheduled/supplied coverage plus dispatch/skipped status and failure stage. Deliberately conservative fixed raw evidence per window: different bar/context snapshots require separate experiment identifiers. No mutation during initial capture; no hostile-object guarantee. Dispatch means invocation of a model recipe, not necessarily estimator.fit. Outcome construction still occurs after prediction. Preprocessing and estimator recipes unchanged.

Local suite expected 156 methods, 139 prior + 17 candidate. Actual revision 2 results not yet obtained. Local runner unchanged. When released, review exact tested commit and changed blob identities, compile and execute allowlisted suite once, reproduce all three revision 1 findings using both cadences and both reused-window role combinations, inspect same-key and row-count mutations after preflight, partial-prefix/vintage controls, failure coverage and actual dispatch accounting including mid-dispatch and post-prediction errors. Reuse prior positive evidence only for unchanged code; reject any remaining correctness defect. Report complete evidence and limitations; no new source changes to get a pass.

Public code and synthetic inputs only. No real historical admission, acquisition, broker calls, credentials, confidential data, actual market model training, holdout access, spending or source merges. Statistical validation, calibration and option economics remain outstanding. Final review report path after release: reviews/RESEARCH-021-023-r2.md on review/cts-results. Until release, conserve premium credits.
