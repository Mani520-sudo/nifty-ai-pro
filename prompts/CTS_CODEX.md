# NIFTY AI PRO — independent Codex review inbox

## Current task: RESEARCH-020 revision 4

Exact proposed patch: https://github.com/Mani520-sudo/nifty-ai-pro/issues/27
Pinned research base: `80b937cf39dbffd2efe95efcb94ce7427edcfa11`.
Revision 3 review: https://github.com/Mani520-sudo/nifty-ai-pro/blob/2dc65def8a1a42c7d9036b8d5561da86baacc2e5/reviews/RESEARCH-020-r3.md

Verify exact pinned artifacts, sole fenced UTF-8 diff length/SHA-256 (normalize CRLF to LF, retain final LF), apply unchanged in disposable detached checkout. Only research_evaluation.py and tests/test_research_evaluation.py added. Revision 4 preserves the approved-in-principle same-input replay approach and unchanged planner. It uses the reconstructed canonical plan for all scope/selection decisions and explicitly typed exact original-label tokens, with a documented bounded index/scalar domain.

Focus on reproducing both revision 3 defects at both native cadences, inner and outer fold openings with equal-valued float/NumPy float values and -1/0/+1 ns, exact large mixed integer/float labels, nested tuple labels, MultiIndex levels and codes, empty/repeated labels, name/type/dtype distinctions, timestamp and timedelta controls, bool/integer/float, signed zero, missing kinds and unsupported label/index types. Check the token comparison never invokes lossy numeric coercion and fails closed; verify supported-domain changes are documented. Check unchanged planner and prior mixed-table replay controls without repeating unchanged formula reviews. Run final regression once: 12 proposed +125 prior =137 tests. Report actual test evidence, identities and remaining limits. Author has not executed revision 4 tests. Existing Mint bridge research profile remains restricted; no bypass.

Public source and generated synthetic fixtures only. No acquisition, real data, training, broker calls, secrets, confidential data, holdout access, expenditure, source commits or merges. Missing authenticated source release and original artifact evidence remain separate blockers. No authorization to train.

Publish complete independent Markdown at `reviews/RESEARCH-020-r4.md` on `review/cts-results` using authorized access; preserve earlier reviews and verify remote file. If upload unavailable return full report in chat. Verdict APPROVE / CHANGES REQUIRED / BLOCKED for exact synthetic patch. Conserve premium credits.
