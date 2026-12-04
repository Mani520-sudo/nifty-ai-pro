# Prospective recorder operating plan

Capture future observations on the personal Linux Mint laptop. The custody boundary is the recorder's dedicated systemd identity and private state directory. Keep that identity, root access, backups and the live host outside model-development environments. Historical acquisition and the sealed warehouse have separate storage and access requirements.

## Sources and scope

| Observation | Contract and interpretation |
|---|---|
| NIFTY 50 and India VIX | Subscribe by the two NSE index keys in full mode. Store observed LTPC fields and provider envelope time. |
| Dated CE, PE and futures | Supply a same-session, pre-open master with key, segment, underlying, instrument type, expiry, lot size and option strike. Preserve its source and as-of time. Each session fixes the approved basket. Cross-check options against GET /v2/option/contract with instrument_key=NSE_INDEX\|Nifty 50. Futures depend on the operator's independently verified dated master. |
| Book, trades, open interest, IV and Greeks | Decode the SDK's V3 FeedResponse. Retain available bid/ask prices and quantities by level, first level, LTP, last-trade time and quantity, cumulative traded volume, OI, IV, delta, gamma, theta and vega. Cap full-mode depth at five. Proto3 implicit scalar defaults have ambiguous presence and are omitted. |
| News metadata | Optional session-start sample using GET /v2/news, category=instrument_keys, the NIFTY index key, page 1, size 10. Requires separate rights evidence in the reviewed scope. Store provider publication value, receipt time and hash of the article link. Index coverage, timestamp semantics and subscription entitlement require local verification. There is no claim of continuous or complete news coverage. |

The only other HTTPS route is GET /v3/feed/market-data-feed/authorize. The returned WSS URL must match the exact reviewed Upstox hostname. Send one binary JSON subscription for the fixed basket. Keep normal TLS peer verification. Use the official SDK only for its generated schema. The V3 envelope supplies currentTs, and LTPC supplies last-trade time. Neither establishes the time of a depth change. No exchange packet sequence appears in this schema. The recorder marks observable interruptions, idle connections, malformed batches and feed timestamp discontinuities. Silent per-instrument loss cannot be ruled out. Frame age alone cannot certify executable quote freshness.

The public SDK provides the route and model evidence. Access to all four developer documentation pages was denied by the Cloud proxy. Verify the current analytics-token scope, account-specific pricing, news access, combined subscription limits, permitted use and retention on the personal laptop before review. The numeric limits in the synthetic scope are software examples. [SDK feed example](https://github.com/upstox/upstox-python/blob/e3989085d2bf377831bde08dd683fe03c6d3414c/examples/websocket/market_data/v3/websocket_client.py) · [SDK news example](https://github.com/upstox/upstox-python/blob/e3989085d2bf377831bde08dd683fe03c6d3414c/examples/news/code/get-news.md) · [Analytics token](https://upstox.com/developer/api-documentation/analytics-token/) · [V3 feed](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/) · [Usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/) · [Rate limits](https://upstox.com/developer/api-documentation/rate-limiting/)

## Offline rehearsal

From the repository root with Python 3.12 and requirements-prospective.txt installed, run the following. The generator writes an expired synthetic scope without approval. Replay uses a temporary database and outputs event counts.

```sh
fixture_dir=$(mktemp -d)
python -m prospective.synthetic "$fixture_dir"
python -m prospective.recorder --root "$fixture_dir" dry-run
python -m prospective.recorder --root "$fixture_dir" replay --synthetic-file "$fixture_dir/synthetic.ndjson"
python -m unittest discover -s tests -p 'test_prospective*.py'
```

## Personal laptop installation and review

1. Use Linux Mint with systemd credentials, a synchronized clock and Python with venv support. From the reviewed checkout run `sudo ./prospective/install.sh`. This installs the program in /opt/nifty-prospective and the disabled system units. Run `./prospective/status.sh` to inspect activation and exit status.
2. An administrator prepares /etc/nifty-prospective with root-owned mode-0600 files named scope.json, approval.json and upstox_token. Obtain the read-only analytics token locally. The service receives private copies through systemd credentials. Do not place this directory in backups or shared storage unless separately authorized.
3. Use the shape of the generated scope for a real independently sourced calendar and master. Supply dated IST opening and closing instants, including exceptional sessions, and calendar_evidence. Omit closed days. Set the exact feed_host, a provider-approved max_subscriptions for the full-mode basket, max_rest_requests and max_connections per IST day across restarts, max_disk_bytes, stale_ms and retention_days. Supply a permitted same-day master and its provenance for each day. Optional news requires a news object with category equal to instrument_keys and its own rights_evidence. Omit news when rights are unknown.
4. Independent approval must contain reviewer identity, rights_evidence and entitlement_evidence references, approved_at and expires_at with offsets, integer incremental_inr equal to zero, and explicit read_only, account_entitlement, local_capture, retention and independent_review booleans. Bind it to the SHA-256 of the scope encoded by prospective.store.canonical and the SHA-256 of the laptop's stripped /etc/machine-id bytes (machine_sha256). Store the first hash as scope_sha256. These fields record a real decision. An administrator must verify the reviewer and evidence and protect the files. Software cannot authenticate a reviewer's assertion by itself.
5. Validate the full laptop units, approved outgoing host, rights, storage isolation and deletion schedule locally. Only after approval, enable the retention timer and then the recorder using systemctl enable --now for nifty-prospective-prune.timer and nifty-prospective.service. The service waits for each reviewed session, closes at the earlier of session close or approval expiry, and exits after its final scheduled session. Restart after refreshing approved calendar, scope or credentials. To revoke immediately or shut down cleanly run `sudo systemctl disable --now nifty-prospective.service`. Leave the prune timer active for retained data.
6. On an authorization, payment or HTTP rate-limit stop, investigate the local account before restarting. REST calls and connection attempts reserve budget before I/O. Transport outages back off from two seconds up to one minute. Duplicate frame fingerprints preserve the first receipt. Compressed observation batches and checkpoints share SQLite transactions. Allow storage for the rollback journal and operating-system reserve. Disk-full stops require operator attention. The timer prunes expired IST dates at midnight and catches up after shutdown. Confirm actual timer execution, encrypted-disk custody, backup exclusions and deletion deadlines against the license. No agent should receive access to the recorder's private state.
