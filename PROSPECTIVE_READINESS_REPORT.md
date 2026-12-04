# Prospective recorder readiness

**Decision: BLOCKED for live acquisition.** The branch is suitable for independent code review and synthetic rehearsal. Only generated fixtures were used for validation.

| Gate | Result | Evidence |
|---|---|---|
| Dependency installation and schema | PASS | Imported FeedResponse from Upstox SDK 2.31.0 with protobuf 6.33.5 and websockets 15.0.1. SDK source distribution SHA-256 was 4f280d9f7a8effecd2b3c8e04239f570b192709cab248adad37923fdfb941634. |
| Recorder regressions | PASS | Nine tests passed. Coverage includes stale and incomplete books, corrupt Protobuf, duplication, interrupted SQLite transaction in a killed child process, restart budgets, capacity stop, credential redaction, calendar/expiry, disconnect and reconnect, scoped news and master immutability. |
| CLI rehearsal | PASS | Dry-run selected five synthetic instruments. Replay consumed three inputs and stored one update and one malformed-frame gap. |
| Repository suite | FAIL | 130 tests ran with 60 error records including subtest errors. Before this branch, 121 tests produced the same 60 errors. Missing tracked inputs include the warehouse lock, phase2b reference code, checksum manifest and Phase 2C reports. |
| Personal Linux Mint systemd installation, timer, NTP, account custody and shutdown | NOT RUN | Installer shell syntax checked. Cloud systemd verification could not create /run/systemd. Validate under the target system manager with the service disabled before activation. |
| Wire contract | PASS for inspected SDK | Confirmed the V3 schema, GET authorization and option-contract routes, SDK subscription encoding and news parameters in official source. No broker session was opened. |
| Current provider policy, free entitlement, independent authorization, subscription/depth and retention limits | BLOCKED | Official policy pages returned proxy HTTP 403. The account, exchange permissions and genuine signed-off evidence are on the personal laptop. |
| Live coverage, publication latency, full-session throughput, loss and recovery | NOT RUN | Requires the approved local session, independently dated calendar and contract master. The feed lacks a quote-level timestamp and packet counter. Data completeness and performance at market rates remain unverified. |

The changes are confined to prospective/, tests/test_prospective_recorder.py, requirements-prospective.txt and the two prospective reports. The implementation uses a reviewed daily futures master and a bounded session-start sample for optional news. The next validation is independent review and a zero-cost, rights-approved laptop pilot. See [the operating plan](PROSPECTIVE_DATA_PLAN.md).
