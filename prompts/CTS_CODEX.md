# NIFTY AI PRO — independent Codex review inbox

## Current task: RESEARCH-020 revision 5

Exact proposed patch: https://github.com/Mani520-sudo/nifty-ai-pro/issues/27
Pinned research base: `80b937cf39dbffd2efe95efcb94ce7427edcfa11`.
Revision 4 review: https://github.com/Mani520-sudo/nifty-ai-pro/blob/e1078a923d69dd46a73b589a8c6cae829a67fc3b/reviews/RESEARCH-020-r4.md

Verify exact artifacts, sole fenced UTF-8 diff length/SHA-256 (normalize CRLF to LF, retain final LF), apply unchanged in disposable detached checkout. Compile both exact Python files before executing tests. Only research_evaluation.py and tests/test_research_evaluation.py added. Revision 5 removes the stray trailing plus in tests and binds represented timestamp labels to exact offsets, DST, fold and observed timezone identity, including fixed-offset dtype metadata for empty temporal indexes. The contract concerns represented row labels, not the full timezone rule database; range construction and frequency metadata are excluded. Planner, canonical integer selection and full same-input replay unchanged.

Focus on the two revision 4 defects. Reproduce offset mismatch on genuine mixed datasets at both cadences, same-name different-offset, nested tuple and MultiIndex, fractional offset where supported, DST/fold, naive/aware, timestamp storage units, empty fixed-offset dtypes and intact controls. Confirm prior precision and replay regression controls; reuse unchanged calendar and formula evidence. Run one final exact combined suite of 13 proposed +125 prior =138 tests after compilation. No diagnostic edits permitted for approval. Report exact identities, commands, results, limitations and blockers. Author ran standalone timestamp-token checks in a different container pandas version, not the exact pinned candidate; full revision 5 tests unexecuted. Mint research profile remains restricted. Conserve premium credits.

Public source and generated synthetic fixtures only. No real data, acquisition, fitting, broker calls, secrets, confidential data, holdout access, spending, source commits or merges. Authentic historical release and original artifact evidence remain independent blockers. No authorization to train.

Publish complete independent report only at `reviews/RESEARCH-020-r5.md` on `review/cts-results` using authorized access. Preserve previous reviews and verify remote file. If unavailable return complete report in chat. Verdict APPROVE / CHANGES REQUIRED / BLOCKED for exact synthetic patch.
