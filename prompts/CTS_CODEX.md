# NIFTY AI PRO — CTS Codex review inbox

Fetch latest instructions for each assignment. Review only current pinned task. No continuous polling or background work requested.

## Current task: RESEARCH-017, revision 1

Independent review of synthetic scheduled multi-timeframe integration, final P3 family. Complete patch and dependency blobs: https://github.com/Mani520-sudo/nifty-ai-pro/issues/24

- Research base: `481b2b132f3e837dc1642548afaf640cbbcdbb34`
- Approved regime review: https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-016-r1.md

## Scope and procedure

Public source and generated synthetic fixtures only, disposable detached checkout. Respect access restrictions. No credentials, confidential data, broker calls, acquisition, real data, sealed holdout, fitting, expenditure, live signals, source commits or merges. Apply patch unchanged.

1. Verify pinned objects and exact issue #24 diff: normalize CRLF to LF, retain final LF, record UTF-8 byte length and SHA-256, git apply --check and apply unmodified. Only research_multiframe_integration.py and tests/test_research_multiframe_integration.py added; multiframe_features.py modified solely for explicit decisions API.
2. Independent oracle: reconstruct each latest scheduled full 1/5/15/30-minute bin from the registered window origin, native cadence, exact variable cutoff and constituent releases. Check exact represented OHLC, returns, intervening-bin completeness, direction and agreement. Compare all 25 descriptors and metadata bin timestamps, per-axis readiness and ordered actually contributing version IDs. No finer synthesis, partial bins, stale substitution, future input, cross-window or cross-date history. Include missing native current with available higher bin, missing latest bin with earlier ready bin, late recovery at equality and one nanosecond late, mixed timezone/resolution, regular/split/evening windows and trailing partial bins. Check unsupported axes, not-due/warmup/history-unavailable distinctions, all agreement states and genuine requested overflow.
3. Verify strict explicit decision and lookback input contract, empty source and empty decisions, differing source and decision indexes, inherited validation. Compare legacy observed-close API against pinned helper, including long fixed delays, nanosecond overflow boundaries, empty/multisegment, repeated labels and exact represented values. Explicit mode must not approximate variable cutoffs or inject placeholder prices.
4. Verify 68/71 candidate columns (25 new descriptors, four bin timestamps only in metadata), prior X and all five prior tables' parity, independent ownership of six output indexes, input nonmutation, optional context, no provenance/timestamp/availability/outcome leakage. Check valid-input prefix/future perturbation invariance for all tables, absent/unreleased equivalence, delayed recovery and P2 isolation.
5. Conserve premium credits: focus reasoning on new code and dependencies, use deterministic scripts for independent oracle, do not repeatedly rerun unchanged suites. Include randomized/adversarial cases and synthetic 75/375 opportunity benchmarks. Run six new plus 111 prior tests once on final candidate, report actual commands, environment, test counts, warnings (including inherited multiframe deprecations), failures and limitations. Do not weaken approval criteria.

## Publication

Publish complete independent report at `reviews/RESEARCH-017-r1.md` on `review/cts-results` using authorized GitHub write access. Commit only report Markdown, preserve previous reports, verify remote file and return link and SHA. If unavailable or restricted, return report in chat.

Return APPROVE / CHANGES REQUIRED / BLOCKED, exact artifact identities, test/oracle evidence, defects, benchmarks and limitations. Author has not executed proposed tests. Approval covers synthetic feature-family integration only, not full-system acceptance. Full Mint acceptance, original warehouse/fee artifacts, source rights/admission, real-data training and profitability remain pending or blocked.
