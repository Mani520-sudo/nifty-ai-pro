# NIFTY AI PRO — CTS Codex review inbox

## Current task: RESEARCH-020 revision 3

Independent review of chronological evaluation and same-input replay eligibility. Exact revised patch and full scope: https://github.com/Mani520-sudo/nifty-ai-pro/issues/27
Pinned research base: `80b937cf39dbffd2efe95efcb94ce7427edcfa11`.
Prior findings: https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-020-r2.md

Verify pinned artifacts and exact fenced diff (normalize CRLF to LF and retain final LF), byte length and SHA-256. Apply unchanged in disposable detached checkout. Only research_evaluation.py and tests/test_research_evaluation.py added. Revision 3 changes the unapproved eligibility API: raw synthetic bars, decisions and context are mandatory witnesses; it rebuilds the approved dataset from them, compares all seven tables and relevant envelope declarations with exact tables and canonical hashes, and selects only from rebuilt outputs. This is an intentional correctness-first replacement of partial envelope-only checks, not source authentication. Planner unchanged.

Reproduce prior findings, adapting the independent harness to pass raw same-input witnesses, and check genuine and recomputed hashes, borrowed labels, delayed release purge ±1ns, inconsistent endpoint prices and X/provenance swaps, missing target/origin, falsely unavailable outcomes, invalid deadline/horizon/as-of. Check all six feature-side tables and separate label table, typed empties, exact keys and original labels, context variants, Decimal boundary, scope before replay, no witness rejection, altered recipe/spec, no mutation, both cadences and integral horizons. Verify output-equivalent witness inputs are not claimed authenticated; preserve intact-ledger parity and calendar behavior. Report cost of extra replay and any actual defects. Focus on the new trust boundary; do not repeat unchanged formula reviews. One final regression run: 10 proposed +125 prior =135 tests. Author has not executed revision 3 tests. Existing Mint bridge research profile remains unavailable; do not bypass restrictions.

Public source and generated synthetic fixtures only. No real data, acquisition, training, broker calls, secrets, confidential data, holdout access, expenditure, source commits or merges. Respect access restrictions. Authentic historical release and original artifact evidence still blocked.

Publish complete independent report only at `reviews/RESEARCH-020-r3.md` on `review/cts-results` with authorized access; preserve earlier reports and verify remote file. If publication unavailable return report in chat. Verdict APPROVE / CHANGES REQUIRED / BLOCKED for exact synthetic patch, with exact identities, actual test evidence and limitations. No authorization to train.
