# Prospective recorder operating plan

The recorder is for a rights-approved, zero-cost session on the personal Linux Mint laptop. Its dedicated service identity owns the private state directory. Keep it outside the historical warehouse, Git checkout, cloud sync, backups and model-development accounts. Use encrypted storage. Review any backup, restoration, media disposal and retention arrangements against the actual license.

## Daily universe and approval

1. Obtain independently verified, licensed local inputs. The calendar JSON contains a source and explicit sessions mapping IST dates to offset-aware open/close pairs. The normalized dated master contains day, source, as_of and contracts. Each row carries the immutable Upstox key, NSE_FO segment, NIFTY 50 underlying key, kind, expiry, lot size and applicable strike. Retain the exact input artifacts locally under their own rights. Calendar closures need no synthetic replacement.
2. Independently approve the template's selection rules and budgets. Its selection object contains calendar_source, master_source, min_strike, max_strike and counts by FUT, CE and PE. The fixed selection orders surviving contracts by expiry, strike and instrument key, taking only the reviewed count of each. This is a deterministic basket rule. It makes no claim of representativeness. The aggregate maximum includes both index keys.
3. Run the offline proposal command below. It generates a new dated candidate with the exact selected records, as-of time, sources and canonical JSON digests of the complete supplied calendar, master and rules. The command fails on missing sessions, wrong sources or insufficient eligible contracts. It writes a new output file in a private directory.

   ```sh
   python -m prospective.stage TEMPLATE.json YYYY-MM-DD CALENDAR.json MASTER.json PRIVATE_OUTPUT_DIR
   ```

4. An independent reviewer compares the candidate against the source files, exchange exceptions, current rights and limits. The administrator deploys the exact reviewed proposal as scope.json. A changed basket, calendar, code or limit requires a new approval. The generator does not issue one. Unattended approval of future unknown masters remains blocked. Overnight capture requires an already approved scope available at that time. If the necessary master arrives later, report the missed checkpoints and start only after review.
5. During preflight, GET /v2/option/contract uses the NIFTY index key. GET /v2/instruments/search requests NIFTY, NSE, FO, FUT and 30 records. The recorder matches reviewed identities, expiry, lot, underlying and applicable strike against the returned keys. Missing keys, including ones outside the first search page, block the basket. The selected master is stored immutably. These checks were exercised with synthetic payloads only. [Official futures search example](https://github.com/upstox/upstox-python/blob/e3989085d2bf377831bde08dd683fe03c6d3414c/interactive_examples/instrument_search/search_futures.py)

## Scope and custody

Use the synthetic generator for the basic sessions and master layout. Set a newly reviewed store_id (UUID) at initial provisioning, max_rest_requests and max_connections per IST date, lifetime_limits with integer REST and connection ceilings, max_subscriptions, max_disk_bytes, retention_days, stale_ms, clock_tolerance_ms and the exact feed_host. Preserve the store ID and cumulative counters across approvals. Provision the store only once.

The approval records reviewer, rights_id, rights_evidence, entitlement_evidence, approved_at, expires_at, integer incremental_inr equal to zero, and explicit read_only, account_entitlement, local_capture, retention, independent_review and raw_frames permissions. News also requires news_metadata permission. The maximum approval interval is 30 days. Use an earlier expiry for stricter source rights. Bind machine_sha256 to the stripped laptop machine ID, scope_sha256 to prospective.controls.digest(scope), and code_sha256 to prospective.controls.code_digest() from the reviewed distribution. The code digest includes the generated wire schema and hashed requirements. Root-controlled files preserve an administrator's actual review decision. Independent review, account ownership, rights evidence and zero cost require human verification.

## Sessions and evidence

Only listed sessions are scheduled. When news is approved, supply category=instrument_keys, explicit publisher_hosts, rights_evidence, start_by_day, interval_minutes (5–240), and any approved optional licensed_fields (entities, revision, parent). Bounded first-page polls run from the approved overnight start through the pre-open window, including 08:00 IST. Missed checkpoints produce gaps. The metadata includes the permitted canonical article URL (query and fragment stripped), source publication time, first local receipt, source and rights reference. Publisher hosts must support that URL identity scheme. Missing revision or entity fields remain unknown. Never substitute receipt for publication. Coverage is a page sample of up to ten records. No full text, guaranteed completeness or continuous intraday news rights have been established. If Upstox coverage or rights are insufficient, evaluate a separately licensed timestamped exchange-announcement feed before adding any new route. [Official news parameters](https://github.com/upstox/upstox-python/blob/e3989085d2bf377831bde08dd683fe03c6d3414c/examples/news/code/get-news.md)

At 09:00 IST preflight checks the master, token-authorized read routes, clock and disk state. Normal 09:15 collection starts at the reviewed open, subject to successful preflight. A late restart repeats the checks. Earlier exceptional opens require separate scheduling review. Chrony tracking supplies signed system-clock correction and root-distance uncertainty in milliseconds. An unavailable measurement or excessive absolute correction plus uncertainty stops the session.

The WSS authorization route is GET /v3/feed/market-data-feed/authorize. Follow only the reviewed TLS host, retain configured proxies, and submit a binary full-mode subscription. The recorder checks the authorized time window before dispatch, during REST body reads, after handshake, before subscription and after receipt. A blocking operation already dispatched may take until its timeout to return. Results received outside authorization are discarded.

Accepted frames retain their exact bytes, SHA-256, schema digest, approval/scope/master/code digests, rights ID, source, provider envelope and receipt times, and clock measurement. Snapshots reset on reconnect. Normalization extracts available LTPC, first and deeper quotes with quantities, volume, OI, IV and option Greeks. Absent implicit proto3 values can mean zero or absence. Unprojected fields remain in the original bytes. Unknown quote timestamps and sequence numbers stay unknown. Per-key silence, malformed frames and lost snapshots are recorded as gaps. Receipt of a fresh envelope does not certify book age, fills or lossless coverage. Out-of-scope and undecodable payloads are excluded from raw storage. [Official V3 example](https://github.com/upstox/upstox-python/blob/e3989085d2bf377831bde08dd683fe03c6d3414c/examples/websocket/market_data/v3/websocket_client.py)

## Installation and recovery

Use CPython 3.12, x86-64 Linux Mint, systemd credentials and chrony. For an offline rehearsal in a private temporary directory use the following commands.

```sh
python -m pip install --require-hashes --only-binary=:all: -r requirements-prospective.txt
fixture_dir=$(mktemp -d)
python -m prospective.synthetic "$fixture_dir"
python -m prospective.recorder --root "$fixture_dir" dry-run
python -m prospective.recorder --root "$fixture_dir" replay --synthetic-file "$fixture_dir/synthetic.ndjson"
python -m unittest discover -s tests -p 'test_prospective*.py'
```

On the laptop, the reviewed installation command is `sudo ./prospective/install.sh`. It installs pinned wheels and disabled units. Put root-owned mode-0600 scope.json, approval.json and upstox_token in /etc/nifty-prospective. After independent approval and custody verification, manually start nifty-prospective-provision.service for a genuinely new empty store. After verifying it, the administrator can enable and start nifty-prospective-prune.timer and nifty-prospective.service. Use ./prospective/status.sh for status. For immediate revocation create /etc/nifty-prospective/REVOKED and run `sudo systemctl disable --now nifty-prospective.service`. Keep retention active. systemd copies credentials at startup, so restart only with newly reviewed inputs.

REST requests and connection attempts reserve budgets before transmission. Daily limits, transient clock failures and session network exhaustion permit the next approved session to run. A 429 stops the current session, persists the cooldown and honors Retry-After. Authorization or cost denial requires new independent review. Review an exhausted lifetime cap explicitly. The service has bounded connection backoff and no unconditional restart. SQLite commits use full synchronization. A separate fsynced budget checkpoint verifies the store identity, inode, counters, cooldowns and registered retention. Loss, replacement or interrupted checkpoint publication blocks collection. Reconcile independently before recovery. Never delete, reinitialize or reset a previously used store to regain budget. Host rollback of both files together requires separate operator custody controls.

Retention deletes only dates with a stored reviewed deadline and retains accounting. A writer crossing an IST date boundary prunes while holding the lock. The timer retries every 15 minutes, including after contention, and can open the store for maintenance at the application limit. SQLite uses secure deletion and reserves space for its rollback journal. An exhausted physical filesystem still needs operator recovery. The logical cap and headroom are intentionally conservative. Confirm timer operation, disk pressure and filesystem deletion behavior on the actual laptop.

Confirm the current account-specific terms before any activation. [Analytics token](https://upstox.com/developer/api-documentation/analytics-token/) · [V3 feed](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/) · [Usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/) · [Rate limits](https://upstox.com/developer/api-documentation/rate-limiting/)
