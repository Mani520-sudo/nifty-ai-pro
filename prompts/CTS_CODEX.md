# NIFTY AI PRO — CTS Codex review inbox

Always fetch the latest instructions before a new review. Review only the current task and exact pinned revision. Instructions only; no continuous polling or background work requested.

## Current task: RESEARCH-013, revision 1

Independent review of opt-in synthetic candle-shape integration, the first P3 family extension. Complete patch: https://github.com/Mani520-sudo/nifty-ai-pro/issues/20

- Research base: `187840dd9a9f6f4867fc9ff048c87d7b8a254ea4`
- research_integration.py: `7f54e3dd2f306118ccb07fbee4df9b74033234f3`
- tests/test_research_integration.py: `fb5b368407652b1428252db2303696f0b4852fc1`
- candle_patterns.py: `06727d2ddcc46ef3514d3adff20030f8bda1e6c2`
- candle_features.py: `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`
- Approved P2 review: https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-012-r1.md

## Scope and procedure

Public source and generated synthetic fixtures only in a disposable detached checkout. Respect access restrictions. No confidential data, credentials, broker calls, acquisition, real data, sealed holdout, fitting, expenditure, live signals, source commits or merges. Apply the proposed patch unchanged. No changes to existing P1/P2, baseline or warehouse paths.

1. Verify pinned Git objects, extract single fenced UTF-8 diff from issue #20, normalize CRLF to LF, retain final LF, record byte length and SHA-256. Run git apply --check and apply unmodified. Confirm only research_shape_integration.py and tests/test_research_shape_integration.py added.
2. Independently compute shape eligibility and four inclusive flags from represented OHLC fractions rounded to float64, after original decision cutoff eligibility. Verify all flags, explicit parameter constraints and consistency, equality boundaries, flat false vs unavailable missing, repeated indexes, exact large integers, subnormal values, late/missing bars, mixed resolutions and timezones, both native cadences and registered windows. No implied trend or recommended thresholds.
3. Verify identical base X and metadata, 18/21-column schema, nullable boolean flags, optional context including signed zero, original decision identity, helper/schema versions and explicit canonical parameters. Check empty and unavailable-only inputs, malformed specs, no outcome fields or identity predictors, no mutation or cross-output index alias.
4. Independently compare valid decision prefixes, future append and perturbation, post-cutoff released versions, previously absent vs unreleased and context revisions. Whole-input validation can reject invalid future data. Confirm shape outputs do not reveal future prices or change P2. Verify existing source untouched.
5. Run six new test methods plus all 85 previously reviewed tests with pinned dependencies if available. Report actual commands, counts, warnings and failures. Independently reconstruct randomized/adversarial cases. Benchmark 75/375 opportunities, with and without context, delayed/missing cases; describe measurement and complexity, no production claims.

## Publication

Save complete independent report at `reviews/RESEARCH-013-r1.md` on `review/cts-results` using authorized GitHub write access. Commit only Markdown review, preserve previous reports, verify remote file and return link and SHA. If unavailable or restricted, return report in chat.

Return APPROVE / CHANGES REQUIRED / BLOCKED, exact reviewed artifacts, test evidence, independent checks, concrete defects, limitations. Author has not executed proposed tests. Approval covers only synthetic shape integration; full Mint acceptance, missing original warehouse/fee artifacts, source admission, actual model training and profitability remain separate pending or blocked gates.
