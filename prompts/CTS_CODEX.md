# NIFTY AI PRO — CTS Codex review inbox

## Current task: RESEARCH-019 revision 1

Independent review of synthetic dataset contract and separate outcome ledger. Complete exact patch and dependency identities: https://github.com/Mani520-sudo/nifty-ai-pro/issues/26

Research base: `1d321f4a3382dd94b2c1af982bd9fe6c4e23664f`
Consolidated engine audit: https://github.com/Mani520-sudo/nifty-ai-pro/blob/review/cts-results/reviews/RESEARCH-018-r1.md

Use public source and generated synthetic fixtures only, disposable detached checkout. Verify pinned identities and exact fenced UTF-8 diff length/SHA-256 (normalize CRLF to LF, retain final LF); git apply --check and apply unmodified. Only research_dataset.py and tests/test_research_dataset.py added.

Review the dataset seam, not the previously approved formulas. Independently verify composite keys (snapshot, source, instrument, registered window, native cadence, exact close/cutoff), horizon-specific label keys, collisions and duplicate rejection, scheduled denominator, local labels, all six feature-side tables and separate outcome parity. Check explicit 68/71 ordered schema, nullable categorical/boolean fields, missingness, empty input, disabled/enabled context, prefix/future and later-label independence, table hash canonicalization including signed zero, row/column order and types, index ownership and mutation detection limitations. Check Decimal conversion before float rounding, exact represented values, underflow/overflow, mixed scalar rejection, unknown releases, wrong lineage/partition. Distinguish declared synthetic namespace from authenticated snapshot and hashes from signatures; no authorization is conferred. Review documented limits on combining incompatible windows/configurations.

Conserve premium credits: focus on new code, deterministic independent checks, one final run of six proposed plus 117 prior regression methods. Report actual commands, exact artifacts, independent counts, defects and limitations. Do not weaken approval gates.

No real data, fitting, broker calls, acquisitions, paid resources, credentials, private or employer data, holdout access, source commits or merges. Respect access restrictions. Missing original artifacts and authentic release/rights evidence remain independent blockers. Publish complete Markdown only at `reviews/RESEARCH-019-r1.md` on `review/cts-results` using authorized write access, preserve previous reviews, verify remote file and return link/SHA. If unavailable return report in chat.

Verdict APPROVE / CHANGES REQUIRED / BLOCKED for exact synthetic patch. Author has not executed tests. No actual training or source admission authorized.
