# Consolidated independent review request — 2026-12-04

Status: BLOCKED pending independent verdict and actual custody verification. Prepared by the implementing assistant, NOT an independent approval. Review once across the whole transition; no repeated unchanged preliminary audits.

## Pinned candidate and evidence

Source commit e6badbce55f1a3574965bb22fe070f55b907cf3e. Review documentation through c2c897ebb4ef6971cddc4ecafb8616f61c973e8f. Production plan SHA256 3ab18e3ed9a19f904fa0d5015e703a2b48b6d0895bc27df8ce499d9380c41b94. Source scope SHA256 99abc728e102b459a4522b53b002455a1f05fb0259f61868847d237aa1338493. Owner approved proposed cap, not yet final effective implementation. Prior Codex verdict was conditional policy acceptance only. Operator reported 202 regression tests passing, two frozen reference integrity tests included, and targeted log OK (39 expected, exact count not shown in supplied excerpt). Local historical test dependencies were restored; original lockfile hash and supplemental fixture manifest should be recorded in a reproducible private bundle. See amendment draft for original evidence and limits.

## Public provider documentation checked December 4, 2026

- https://upstox.com/developer/api-documentation/api-usage-policy/ : current search result states private historical analysis within rate limits, local and long-term private storage, private backtesting and ML research permitted. Direct page open failed in the research tool; reviewer should inspect original policy locally and record the version/date.
- https://upstox.com/developer/api-documentation/analytics-token/ : free, one-year read-only token, historical data listed, no static IP for that category.
- https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/ : India VIX explicitly identified as NSE_INDEX|India VIX, custom minute intervals, general minute history from Jan 2022, 1–15 minute interval max one month per request, timestamps denote candle opening.
- https://upstox.com/developer/api-documentation/rate-limiting/ : verify applicable current non-order limits and any account restrictions.

These are public general policy statements, not verified account billing, confirmed access to every 2024 VIX session, retention after a plan change, or a resolution of previous provider denials. Do not probe a restricted endpoint, purchase a plan, or share token/data to establish a review.

## Implementer's preliminary review and outstanding gaps

Reviewed forward_production.py, forward_production_budget.py, forward_provision.py and forward_witness.py. The candidate includes fixed jobs/caps, explicit pre-I/O reservations, replayed ordered accounting events, protected path checks, one-time registration and completion markers, and an unexpired exact-plan approval requirement. No proof of actual privileged deployment or independently authenticated reviewer identity. Provisioning and runner import dependencies before verify_code; root-controlled interpreter, all imports and dependency files must therefore be independently established BEFORE running any privileged code. No live filesystem append-only enforcement / real provisioning / process-kill test reported. Current log relies on retained filesystem history and truthful evaluator settlements: it is not an independent off-host witness against privileged rollback or false settlements. Verify acceptance of this explicit threat model or require a stronger service. No automatic recovery of interrupted provisioning/attempts. Missing legacy registration does not establish no prior grant. Existing named worker inactive/disabled only, not proof every credential-bearing path retired. Original warehouse record/approval hashes match, independence not authenticated; retrospective rights and disposition remain unresolved. Do not construct activation JSON solely from this request.

## Single independent review scope and decision

Review exact source, restored fixtures, protected local evidence, prior approval provenance, registration history, unresolved earlier provider restrictions, account entitlement and cost, private retention/use (including any relevant downgrade), actual deployment custody and append-only threat model. Check that no data admission, 2026 sealed data, order execution or training is enabled. Preserve prior records; do not mint another allowance or reset historical usage. Return one consolidated verdict (ACCEPT DESIGN / BLOCKED), and for each unresolved material issue state concrete evidence or change required. Distinguish design acceptance from final dispatch authorization. If evidence cannot be inspected, mark not verified. Never generate approval or activation documents in this review. Do not read/export prices, credentials, raw market data, private approval text or sealed files. Public repository must not contain sensitive evidence. A successful review is necessary but not sufficient for final operational authorization and owner acceptance.

Effective additional operations: 0. Effective additional bytes: 0. Planned one-time ceiling if independently authorized: 24 attempts, 8 MiB for eight April 2024 VIX jobs only, zero incremental INR. Legacy total UNKNOWN.
