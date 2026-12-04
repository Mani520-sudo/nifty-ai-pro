# Architecture v1.2 candidate — restricted forward allocation amendment

Status: DRAFT, NOT EFFECTIVE. This is an amendment candidate to frozen v1.1, not a replacement of its other requirements. Owner accepted the proposed cap; operator-supplied independent Codex verdict accepted option B conditionally on 2026-12-04. See the ADR at commit 3fcd8f5cc3aa196d3ef42e4083c35ac416a7bad7. Final owner acceptance and independent implementation review remain outstanding.

## Accounting policy delta

Preserve v1.1, existing accounting and original approvals. Legacy actual usage remains UNKNOWN; the recorded floor is not a verified lifetime total. Retire all legacy dispatch routes before any future allocation is active. A single forward allocation is proposed: 24 attempts, 8,388,608 charged bytes, at most three attempts per job, exactly India VIX native 1m/5m for 2024-04-08, 12, 15, 16. Reserve 3 MiB plus EOF probe for every attempt before I/O. No reset, renewal, new provider, alternate account, live collection, expiry discovery, training, or sealed prices. INR 0 incremental spend; INR 2,000 project budget and INR 500 cumulative paper loss cap unchanged. An outstanding provider restriction prevents activation. Legacy retention/use is separately blocked; preserve/quarantine as required by rights and custodian disposition. No false opening balance or approval.

## Implementation delivered in this draft

The standard-library-only forward_budget.py operates exclusively on synthetic SQLite fixtures. It does not access provider APIs, read market prices, modify actual account state, authenticate approvals, or expose a CLI. It serializes reservations via BEGIN IMMEDIATE; fixes the allowed eight job identities; charges the full reservation before simulated I/O; preserves unknown-size charges; blocks duplicate allocation within a single database, successful-job replay, pending attempts, denial, invalid settlements, missing database, legacy holds/cooldowns and unsettled legacy reservations. There is intentionally no recovery path for pending/blocked attempts in this prototype.

Ten new tests passed in the assistant's isolated Python 3.13.5 environment, without any broker token or real market data. Command: python -m unittest -v test_forward_budget. Test runtime 0.238 seconds. Git blob identities verified against the files uploaded to this branch:
- forward_budget.py: a0b03373a35da0d045fff981e307beb51058b083
- test_forward_budget.py: d82fd1d2706886618fdcaacb0eab8ea33f6d921b

This is component-level synthetic evidence only. The previous 202-test suite was not rerun here; actual supported Python 3.12/DuckDB 1.5.3 integration remains untested.

## Remaining production implementation gates

1. Custodian inventories actual registered stores and all legacy provider-capable entrypoints, services, credentials and in-flight work. Stop and verify no active collector; retain originals and immutable aggregate evidence, registrations, holds, cooldowns and uncertain charges. No clearing a hold merely because the policy changes. Establish dated retention disposition and account rights. Do not copy protected data into GitHub.
2. Design a single authoritative custodian-controlled registration and durable accounting ledger that binds the actual legacy fingerprints, approved policy version, source scope, plan and implementation identity. A trusted external monotonic witness or independently maintained append-only checkpoint is needed to detect restoration/replay of the whole ledger. A SQLite file alone cannot establish this guarantee; the prototype's synthetic fixture identity is not an authentication mechanism. Missing or replaced state must prevent dispatch, not trigger new initialization. Prohibit duplicate grants even under concurrency and rollback. Design authorized recovery with no counter rollback. Test with process-level races, forced termination and restored old copies, not only threads.
3. Retire legacy dispatch paths in the actual environment, including old checked-out versions, warehouse tools, pilot tools and any scheduled service. Code-level flags alone cannot prevent older programs from running; review access controls and service/credential custody. Integrate the reviewed new budget with the existing rights-aware acquisition runner's exact request/response logic, account-wide holds, pre-I/O reservation and plan-bound approval checks. No direct or alternate runner. Use reviewed production paths and actual provider contract; enforce rate-limit and denial behavior. Require the reviewer to authenticate evidence and approvals and record expiry. Recompute plan and source hashes after integration.
4. Full synthetic regression and local Python 3.12 / DuckDB 1.5.3 validation; independently review the actual code and deployment controls. Owner final approval of effective v1.2. Confirm actual Upstox account entitlement, incremental fee status, prior denials, retention conditions after downgrade, and independent exact-plan dispatch approval. No provider I/O before all gates pass.

Effective allowance: 0 operations / 0 bytes. This draft does not implement production dispatch, retirement, migration, or rollback detection. Do not merge or deploy as a completed acquisition transition.

## Follow-up integration evidence

Added forward_replay.py: a synthetic journal adapter for the actual warehouse_fetch.fetch protocol, with a fixed in-memory HTTP opener, fixed fixture token, exact VIX route checking and pessimistic interruption accounting. No live token input or network path. Added a separate checkpoint history with locked check/commit/append and fsync. A restored older database, missing checkpoint, direct uncheckpointed commit or incomplete checkpoint stops operation while the original witness is retained. This is not protection against jointly restoring both files or a privileged writer; independent production custody remains mandatory. The current fixture blocks the entire tranche after any non-success transport result rather than attempting provider recovery.

On 2026-12-04, 16 tests passed in isolated Python 3.13.5 (10 original + 6 checkpoint tests, 0.279 s). Verified exact uploaded Git blob hashes: forward_replay.py 639b38d71a056a1ba2ee237d0f7cdeb05bb12b1c; test_forward_replay.py cc1c08ba05f03e8366fe421af384439b8b94d550. Three additional real-fetch fixture tests are written but not yet run: the isolated environment cannot resolve GitHub and does not contain the full repository dependencies. Run all 19 new tests on a clean pinned local checkout with Python 3.12/DuckDB 1.5.3. Production retirement, actual account migration, protected monotonic witness, plan approval and full regression still pending. No provider traffic or spend.


## Operator local validation — 2026-12-04

Operator supplied terminal output for pinned commit 694ac4a7624bafdd110db5c67510a4ecc2aff5ab: Python 3.12.3, DuckDB 1.5.3, `python -m unittest -v test_forward_budget test_forward_replay`, all 19 tests OK in 6.584 seconds, zero reported failures. Includes all three previously unrun transport fixture tests. This is operator-reported test evidence; not independent certification, full regression, real provider entitlement, live dispatch, or completed production migration. Remaining production safeguards and review gates above are unchanged. Effective additional allowance remains zero. No credentials or raw data included.
