# NIFTY AI PRO — CTS Codex review inbox

Always fetch the latest instructions before a new review. Review only the current task and exact pinned revision. Instructions only; no continuous polling or background work requested.

## Current task: RESEARCH-014, revision 1

Independent review of opt-in synthetic point-in-time trend integration, second incremental P3 family extension. Complete patch: https://github.com/Mani520-sudo/nifty-ai-pro/issues/21

- Research base: `068a8324d327573f5bd8f8e736f3e4d9d93d31c4`
- Exact dependency blobs: see issue #21.
- Approved shape integration: https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-013-r1.md

## Scope and procedure

Public source and generated synthetic fixtures only in a disposable detached checkout. Respect access restrictions. No confidential data, credentials, broker calls, acquisition, real data, sealed holdout, fitting, expenditure, live signals, source commits or merges. Apply proposed patch unchanged. No changes to existing P1/P2, shape, baseline, warehouse or risk paths.

1. Verify pinned objects and exact dependency blobs from issue #21. Extract single fenced UTF-8 diff, normalize CRLF to LF, retain final LF, record byte length and SHA-256. Run git apply --check and apply unmodified. Confirm only research_trend_integration.py and tests/test_research_trend_integration.py added.
2. Independently reconstruct longest contiguous visible suffix for each cutoff, then calculate all eight EMA/MACD/RSI/ROC/efficiency indicators using exact arithmetic and documented seed/recurrence rules, not the production helper as oracle. Check per-field warmup, flat/subnormal/extreme values, exact representability, output overflow, dependency IDs and state. Test both native cadences, ordinary and split windows, mixed timestamp resolutions/zones, missing slots, late current or historical releases, equality and one-ns edges, delayed-history replay only at later decisions, no stale fallback.
3. Verify unchanged prior X/metadata, 26/29-column schema, optional context, canonical shape and trend specs, schema/helper versions, strict explicit periods and integer close representation including empty prefixes, very large periods, repeated labels, input nonmutation, independently named output indexes and no provenance, outcome or identity predictors.
4. Independently compare valid-input decision prefixes, future appends and perturbations, absent vs unreleased dependencies, delayed recovery, context revisions and P2 outcome isolation. Compare X, decision metadata and new history table. Document whole-batch validation and any causal-contract defect.
5. Run six proposed tests plus all 91 reviewed methods on pinned dependencies if available. Report actual commands, counts, warnings and failures. Add independent randomized and adversarial checks. Benchmark 75/375 opportunities with complete, late and missing bars; explain dense quadratic replay and exact arithmetic cost; no production claims.

## Publication

Save complete independent report at `reviews/RESEARCH-014-r1.md` on `review/cts-results` using authorized GitHub write access. Commit only Markdown review, preserve previous reports, verify remote file and return link and SHA. If unavailable or restricted, return report in chat.

Return APPROVE / CHANGES REQUIRED / BLOCKED, exact artifacts, test evidence, independent checks, defects and limitations. Author has not executed proposed tests. Approval covers synthetic trend integration only; full Mint acceptance, original warehouse/fee artifacts, source admission, training and profitability remain separate pending or blocked gates.
