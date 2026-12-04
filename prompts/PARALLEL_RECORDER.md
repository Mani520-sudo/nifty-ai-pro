# PARALLEL TASK — PROSPECTIVE MARKET DATA RECORDER

Read AGENTS.md, prompts/CODEX_MASTER.md and the
frozen architecture. Understand the full project.

Another Codex agent is implementing historical
acquisition corrections in PR #1.

DO NOT modify its files or duplicate its work.

Work on a separate branch:
acquisition/prospective-recorder

OBJECTIVE

Prepare a production-quality, read-only recorder
for future market observations that are difficult
or impossible to acquire historically for free.

Use the existing Upstox account as primary source.

OFFICIAL REFERENCES

https://upstox.com/developer/api-documentation/analytics-token/

https://upstox.com/developer/api-documentation/v3/get-market-data-feed/

https://upstox.com/developer/api-documentation/api-usage-policy/

https://upstox.com/developer/api-documentation/rate-limiting/

Verify exact current API contracts and entitlements.
Do not assume all documented products are free.

REQUIRED DATA

1. NIFTY 50 index observations.
2. India VIX.
3. Contemporaneously listed NIFTY CE/PE contracts.
4. Best bid and ask prices.
5. Available bid and ask quantities.
6. Market depth within approved subscription limits.
7. Last traded price and volume.
8. Open interest.
9. Implied volatility.
10. Delta, gamma, theta and vega.
11. Dated instrument and contract masters.
12. NIFTY futures observations.
13. Permitted timestamped financial news metadata.

IMPLEMENTATION

- Read-only WebSocket and REST integration.
- Official Protobuf schema where applicable.
- Secure local token handling.
- Exchange timestamps and local receipt timestamps.
- Clock synchronization checks.
- Sequence tracking where supplied by provider.
- Gap detection and duplicate handling.
- Reconnection and bounded backoff.
- Automatic session start and stop.
- Calendar-aware collection.
- Immutable contract identity.
- Compressed local storage.
- Durable recovery checkpoints.
- Explicit disk, request and subscription budgets.
- Private storage outside the Git checkout.
- Data retention and rights checks.
- No fabricated missing observations.
- No simulated execution claims.
- No automatic uploads.
- Dry-run and synthetic replay modes.

Prepare a systemd service template for the
personal Linux Mint laptop.

Service must remain disabled until independent
review and genuine acquisition approval.

Provide a single-command installation runner,
status checker and clean shutdown procedure.

Record prospective observations separately
from the existing sealed historical warehouse.
Do not expose them to model-development agents.

Test disconnects, malformed messages, stale
quotes, missing fields, disk limits, interrupted
writes, restart and credential redaction.

FILE ISOLATION

Create new files only under:
- prospective/
- tests/test_prospective*.py

Also create:
- requirements-prospective.txt
- PROSPECTIVE_DATA_PLAN.md
- PROSPECTIVE_READINESS_REPORT.md

Do not modify existing acquisition adapters,
warehouse modules, shared project status,
architecture or PR #1 files.

MANDATORY RESTRICTIONS

- Synthetic tests only in Codex Cloud.
- No real broker credentials in cloud or GitHub.
- No authenticated live collection in cloud.
- No actual market data uploaded.
- No paid subscriptions or new accounts.
- No spending.
- No real orders.
- No model training.
- No sealed holdout access.
- No invented rights or approval records.
- No weakening existing validation gates.

Deliver working software, tests and evidence.
Document all unavailable features and blockers.
Report PASS / FAIL / BLOCKED / NOT RUN.

Submit a separate pull request.
Do not merge into main.

Complete this assignment in one coordinated task.
