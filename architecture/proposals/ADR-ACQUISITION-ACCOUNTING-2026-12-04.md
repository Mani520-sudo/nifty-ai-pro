# Proposed ADR — legacy acquisition accounting and bounded forward pilot

Date: 2026-12-04
Status: PROPOSED / NOT EFFECTIVE. Owner requested preparation of a budget revision; neither independent acceptance nor implementation nor acquisition authorization has occurred. Frozen architecture v1.1 and existing runner limits remain authoritative. Candidate next architecture version: v1.2, only if explicitly approved and independently reviewed.

## Problem and evidence

The existing cumulative acquisition policy limits 1,800 operations and 201,326,592 charged bytes (192 MiB). It requires authentic, complete opening accounting. Earlier tools did not journal every HTTP retry or original archive download. The operator reported aggregate warehouse and pilot records; the personal Codex read-only review returned BLOCKED, confirmed the Phase 2C ledger and both plan hashes, and could not authenticate the protected original warehouse journal/approval or establish complete prior usage. Do not represent that review as a PASS.

| Scope | Recorded operations or receipts | Recorded bytes |
|---|---:|---:|
| Warehouse | 120 | 37,192,461 |
| Phase 2C pilot | 10 | 147,291 |
| Phase 1 | 12 | 13,631,102 |
| Phase 2A | 6 | 9,794,998 |
| Recorded minimum | 148 | 60,765,852 |

For the known invocations only, the earlier conservative scenario charges 158 operations and 180,765,864 bytes. It is not a verified upper bound on all past usage, and the conditional 1,642 operations / 20,560,728 bytes remainder is not available credit. Original manual archive downloads, missing attempts, outstanding provider decisions, potential overlap and custody need review. The supervisor previously supplied a purported independent warehouse approval that was not genuinely independent; preserve the original unchanged, record this provenance defect, and obtain genuine retrospective disposition on retention and permitted use. No retrospective approval may be backdated. Unknown usage is not zero.

Evidence: prior acquisition review request https://github.com/Mani520-sudo/nifty-ai-pro/pull/1#issuecomment-7415583174 ; operator-supplied Codex BLOCKED verdict. Raw market data, credentials, protected accounting files and original private approvals remain off GitHub.

## Options

A. Keep original limits, reconstruct/authenticate all legacy usage and resolve outstanding provider restrictions; use the existing runner only if the actual opening balance and genuine plan approval allow it. Preferred if evidence is recoverable.
B. If a competent independent reviewer finds that complete legacy reconstruction is impracticable, consider an explicit prospective accounting-policy replacement with a separately bounded, non-renewable pilot allocation. This changes the project's internal budget policy, not the provider's limits, and is NOT authorized by this draft.
C. If neither option can be independently cleared, stop new acquisitions and continue only work permitted by the existing gates (public documentation research and offline synthetic verification). No model fitting or live activation.

## Proposed option B, strictly limited

- Close the legacy acquisition allocation to further dispatch; preserve all original ledgers, anchors, receipts, approvals and pending reservations read-only under their existing custody. Record legacy actual total as UNKNOWN and retain both the measured floor and conditional scenario. Never mark all prior usage reviewed merely to satisfy the existing code.
- Proposed maximum *additional* allocation across all future historical download/import attempts under this revision: **24 operations and 8,388,608 charged bytes (8 MiB)**. No automatic renewal, repeated allocation, reset, plan cloning, alternate account/device/runner or parallel use of the old allowance. The old 1,800/192 MiB ceiling is not a verified historical upper bound. If historic usage were within it, 1,824 operations / 200 MiB would be the illustrative combined policy envelope; actual lifetime usage remains unknown and must not be reported as bounded by that figure. This is a proposed replacement accounting regime for an explicitly limited future tranche, not proof of unused balance.
- Only eligible candidate: eight existing India VIX historical GET jobs for 2024-04-08, 2024-04-12, 2024-04-15, 2024-04-16 at native 1m and 5m. Existing offline plan SHA-256 05f30aac7345735d50b01f7f0c4a70953d7376ab397e8d97688ed1890be4a69c; source scope 99abc728e102b459a4522b53b002455a1f05fb0259f61868847d237aa1338493. These identify the old dry-run, not any revised-engine approval. Recompute both identifiers against the actual reviewed revised implementation. One batch; 3 MiB + EOF probe per Upstox attempt reserved before dispatch, at most three attempts per job; 8 MiB cumulative ceiling may halt before all jobs finish. Charge uncertain outcomes conservatively. Stop on any provider denial, invalid authorization, unreviewed fees, rate-limit or custody issue, or exhausted cap. No automated workaround.
- No expired-derivatives requests in this tranche. The separate November 2025 metadata plan is deferred: documented expiry discovery is six months and actual older coverage and Analytics token entitlement remain unverified. No sealed-period price access, no new provider, no full historical backfill, no prospective live collection.
- Zero incremental INR spending; hard project spending ceiling INR 2,000 unchanged. Paper capital INR 10,000 and cumulative loss ceiling INR 500 unchanged. No orders or real trading. No employer accounts or resources. Confirm account-specific fees/entitlements and rights before authorization. A Plus membership is not an API coverage guarantee; retention after downgrade remains unresolved.

## Required approval and implementation

1. Independent reviewer examines actual protected aggregate accounting and genuine prior authorization evidence locally, verifies available original sources, determines whether reconstruction is possible, and records any unknowable totals and unresolved provider holds. No sharing credentials, raw history or sealed observations with external reviewers. Prior retention/use decision is separate from new dispatch. If continued retention is not established, quarantine pending lawful disposition; do not train.
2. Reviewer explicitly accepts or rejects the proposed accounting-policy change, numeric incremental cap, no-reset invariant, named exact scope, actual account entitlement, zero cost, source rights, calendar and timestamp assumptions. A review of this public draft alone does not authenticate private evidence. Any unresolved provider restriction is blocking. Owner explicitly approves the final ADR and architecture version change; request to prepare this proposal does not sign on behalf of either.
3. Only after acceptance, create a new versioned architecture and isolated implementation PR. Do not mutate frozen v1.1, old ledgers, or the original approval. Build an append-only transition record binding old ledger/anchor fingerprints, unknown legacy balance, accepted ADR and independently reviewed cap; maintain one authoritative shared durable counter, and retire old dispatch paths. Refuse initialization if previously registered state is missing or replaced. Preserve holds, cooldowns and unsettled reservations; fail closed if state cannot be reconciled. No fake opening balance or approval. Do not use a new OS identity/store to obtain fresh allowance.
4. Test synthetically: cross-plan concurrency, loss/replacement/replay of state, no duplicate allocation, crash during reservation/settlement, old-path retirement, expired/revoked approval, provider holds, unknown legacy accounting, cap enforcement and cache/retry behavior. Repeat full private regression with original evidence and pinned DuckDB 1.5.3. Independently review the actual implementation before merge/operation. Recompute exact plan fingerprints and obtain genuine plan-bound acquisition approval; no approval file in this proposal.
5. On any failure, disable dispatch and preserve all records. Rollback means stop collection and restore reviewed matching code/state for offline inspection only; never roll back counters or revive an unused old allowance. End of pilot: freeze accounting and candidate receipts and report coverage/quality; any expansion requires a new separately justified decision and review. No phase advancement or training from a pilot alone.

## Public provider evidence and limitations

Official references: https://upstox.com/developer/api-documentation/api-usage-policy/ ; https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/ ; https://upstox.com/developer/api-documentation/analytics-token/ ; https://upstox.com/developer/api-documentation/get-expiries/ . Prior documentation review is not an authenticated entitlement test. Actual account terms, historical coverage and permission to retain and use particular products must be independently confirmed.

## Decision record

Owner preparation request: received. Owner acceptance of proposed option B and its exact 24-operation / 8,388,608-byte incremental cap at zero incremental INR cost: received in project chat on 2026-12-04. This is conditional policy acceptance, not independent approval, final architecture activation, or permission to dispatch. Final versioned ADR acceptance remains subject to independent review and any resulting changes. Independent policy review: pending (earlier accounting review BLOCKED). Implementation: not started. Effective additional allowance: **0 operations / 0 bytes**. Acquisition, training and live activation: BLOCKED. No funds committed.
