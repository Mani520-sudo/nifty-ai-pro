# Consolidated historical acquisition

Install Python 3.12 dependencies on the personal laptop with `python -m pip install -r requirements-acquisition.txt`. Use `python acquisition.py --dry-run` to list all 24 dataset decisions and their download/import capabilities. The workflow uses no paid services by default.

## Plan once and resume by batch

Use an absolute 0700 owner-only store directory outside the checkout. A manifest accepts explicit `jobs`, deterministic `schedules`, or both. Dates are inclusive from 2022-01-01 through 2025-12-31. A schedule supplies `from`, `through`, `cadence` (daily, cash_sessions, cash_months or year_ends) and a job template. Templates expand in date order after the explicit jobs. Archive imports require individually reviewed hashes. Use the dated membership/contract master applicable to each range.

Example planning input, containing no data or authorization:

```json
{
  "limits": {"operations": 60, "bytes": 8388608},
  "schedules": [{
    "from": "2024-04-01", "through": "2024-04-30",
    "cadence": "cash_sessions", "template": {"dataset": "india_vix"}
  }]
}
```

Run `python acquisition.py --dry-run --manifest PLAN --store STORE`. The output includes exact routes, ordered job specifications, implementation and plan digests, per-source scope digests, batch count and upper bounds. A 50,000-job planning limit bounds memory. A large plan describes demand even when its execution budget cannot fund every job.

An independent reviewer checks each exact route, requested dates, product entitlement, original evidence, permission to automate/download or import, retention, research use, timestamp definitions and zero incremental cost. Review all columns in DATA_SOURCES.md. The existing approval contract requires plan_sha256, reviewer, issued_utc, expires_utc (maximum 30 days), independent_review_approved, calendar_and_exceptions_reviewed, local_only and integer incremental_inr of zero. Each entry in permissions, keyed by provider, needs evidence, rights_id, bulk_local_use, entitlement, retention, personal_research, coverage, timestamp_semantics and the exact printed scope_sha256 for that source. This digest binds dataset, normalized route and the hash of every approved job specification, including private import digests. Confirmation of rights or fees for one product cannot be reused for an altered product list.

For a bounded pilot within a larger plan the reviewer can approve one zero-based integer approved_batch. Run the consolidated entry point on the laptop:

```sh
python acquisition.py --collect --manifest PLAN --store STORE --approval APPROVAL --batch 0
```

Rerun the same command after interruption. A completed receipt is checked and reused. Larger plans require an explicitly selected and reviewed batch on each invocation. The eight-job pilot ceiling applies even if an approval contains a campaign flag. Expanded execution requires a separate phase decision. For one through eight jobs the batch argument is optional. Upstox or FRED credentials are entered privately only when their reviewed HTTP job needs them. No credentials belong in URLs supplied by the user, plan files, reports, or source control.

## Job specifications

Each job specifies dataset and day. HTTP routes are constructed by the adapter. The archive_sha256 field selects a reviewed local response instead of HTTP for the dual-mode entries.

| Dataset | Mode | Additional fields and interpretation |
|---|---|---|
|india_vix|HTTP|No extra fields for NSE daily OHLC. Supply minutes 1 or 5 for the Upstox V3 index route. Index volume has no traded-volume interpretation.|
|constituent|HTTP|NSE_EQ pipe ISIN, minutes 1 or 5, master_sha256. Dated NIFTY membership required through the last requested session.|
|expired_option, expired_future|HTTP|Full dated NSE_FO instrument key, minutes, master_sha256, expiry and lot. Options require CE/PE side and decimal-string strike.|
|contract_master|HTTP or import|kind option or future; day is expiry. Upstox expired contract listing.|
|oi_volume|HTTP or import|format legacy or udiff, reviewed for that session. One NSE daily FO ZIP, filtered to NIFTY index derivatives. Native volume/OI units and dated expiry/strike/side survive normalization.|
|sessions|HTTP or import|Upstox exchange timings for day. Preserve returned NSE windows as candidates. Independent cash calendar still governs candles.|
|membership|Import|archive_sha256 and original captured_utc on the requested IST day; review custody and digest of historical Nifty Indices CSV. Composition snapshot only.|
|macro|HTTP or import|World Bank annual FP.CPI.TOTL.ZG or NY.GDP.MKTP.KD.ZG requires an original hash and captured_utc before 2026. Dec 31 denotes the end of the reporting year. FRED/ALFRED series FPCPITOTLZGIND, MKTGDPINA646NWDB, CPIAUCSL, GDPC1 or ICSA use the observation's period label.|
|fx, crude, global_indices|HTTP or import|FRED DEXINUS, DCOILBRENTEU, or SP500/NIKKEI225 respectively. Series-specific coverage and rights may preclude use.|
|event_calendar|HTTP or import|FRED release_id 10 (US CPI) or 53 (US GDP), queried for a specific release day. A release date alone supplies no time of day.|
|institutional_flows, corporate_actions|Import|NSE private dated report. FII/DII cash buy/sell/net in INR crore or ex-date and ISIN. Rebalance history remains a separate requirement.|
|rbi, corporate_announcements|Import|Dated official RSS. Preserve publication time and selected metadata. Historical RSS bodies must already be lawfully retained.|
|fixed_option, greeks, historical_quotes, depth, live_news, historical_news, gold|No dedicated selector|Expired CE/PE candles carry fixed identity. See the source inventory for prospective capture designs and missing archives.|

Place approved archives and reviewed master records beside the approval file under filenames equal to their SHA-256. A master JSON record contains universe ("NIFTY 50"), source_reference, valid_from, valid_through, first_known_utc, dataset, instrument, and applicable expiry, lot, side and strike. The reviewer must substantiate it from authentic dated source records. A derivatives candle job requires a segment schedule compatible with the requested grid.

For FRED, day is the official observation label. CPI uses month start, GDP uses quarter start, annual series use January 1 and weekly ICSA uses Saturday week-end. Require an explicit vintage for the requested as-of date. The output_type=1 observation query covers the observation day through that as-of date and selects the single interval active at the right boundary. A left edge clipped to the query start leaves the actual vintage unknown. Empty, truncated, overlapping or wrong-date records cannot supply a candidate value. The single-release dates endpoint binds release_id in the request and may return only the date in the row. A calendar date supplies neither an as-announced schedule version nor a publication instant. [FRED observations](https://fred.stlouisfed.org/docs/api/fred/series_observations.html) · [FRED release dates](https://fred.stlouisfed.org/docs/api/fred/release_dates.html)

Publication is optional. If supplied for FRED, bind publication_sha256 to a private reviewed JSON record containing instrument, day, requested vintage, published_utc and source_reference for the specific revision. The runner checks the selected revision date conservatively. The reviewer must verify the cited release and timezone. Unknown historical first availability stays null. Actual first receipt in this store is recorded separately. All WDI observations require custody evidence via a hash-bound original pre-holdout capture and its timestamp. The provider's lastupdated must precede or equal the capture date. A current API fetch is disabled. Year-end labels and lastupdated never establish historical publication or intraday availability.

The V3 constituent and India VIX candle routes accept an optional inclusive through date in the same calendar month. The cash_months schedule groups open sessions at the requested native interval and splits off development probes and embargo dates. Explicit ranges must respect the same boundaries. The dated master must cover the full request, and every expected open-session timestamp must occur exactly once. Exceptional sessions use the pinned local calendar. Expired derivatives keep single-session plans until separate segment schedules and range entitlement are evidenced. [Upstox V3 historical candle](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/)

## Budgets, custody and recovery

The plan may lower the account ceilings of 1,800 operations and 192 MiB. These are hard cumulative limits across consolidated-runner plans for the same personal OS account. Each network attempt or archive read reserves one operation and a full response plus an EOF probe in a shared SQLite transaction before I/O. The response allowance is 3 MiB for Upstox and FO ZIPs, 128 KiB otherwise. Uncertain reads retain the charge. Known bytes release unused allowance. Cache hits consume zero transfer budget. A plan with less remaining headroom than the next reservation stops early. Metadata/master verification and disk overhead are separate from the transfer cap. For the largest permitted intake, allow space for raw and normalized copies, SQLite journaling and backups. A derivatives ZIP may expand to at most 32 MiB. Measure storage with a small reviewed batch first.

The job ledger enforces bounded retries, retry windows, route identity and integrity. An exclusive store lock protects one plan's checkpoints. A separate account database under `~/.local/state/nifty-acquisition` serializes budget reservations across stores. Back up both stores and both adjacent registration anchors together. Recover a lost registration from its matching backup. These limits cover this runner on one account, with trusted local custody. Earlier usage requires a private, reviewed opening balance before dispatch. Record the entire warehouse consumption including references and failed attempts, with a floor of 120 operations and 37,192,461 bytes. Separately account for prior pilot tools. Exclude reservations already counted in this runner's account journal. Approval field opening_balance contains all_prior_usage_reviewed=true and two records named warehouse and earlier_pilots. Each carries integer operations, bytes and evidence_sha256. Put the corresponding private summary under its digest beside the approval. Its JSON fields are scope (the record name), operations, bytes and source_evidence_sha256, the digest of the custodian's original accounting evidence. The independent reviewer validates the originals, disjoint scope, unsettled charges and any outstanding provider denials before signing. A summary alone cannot authenticate a provider or reconstruct a missing ledger. The account journal freezes this balance once and counts all its existing reservations on top. Unknown pilot totals block activation.

### Recovery on the original laptop

1. Restore the matching private store, account state and adjacent anchors together. Keep old schema 1/2 checkpoints with their original revision for audit. A version 3 plan requires a fresh review and a separate private plan store on the same account journal.
2. HTTP 401 ends the run. Resume with a corrected private credential and valid approval. The original per-job attempt count applies. A known FRED missing-series 400 or 404 is scoped to its job. Empty observations produce a quarantined receipt. A generic 400 or invalid service envelope suspends the source. HTTP 402, 403 and redirects suspend the provider across stores.
3. Obtain a fresh independent approval with the original plan and source scope, naming recovery.source, recovery.attempt_id and recovery.reviewed_utc after the pending attempt and at or before issuance. For a denial or invalid rate-limit window it also needs provider_access_restored=true and provider_evidence_sha256 referencing a reviewed private provider decision. An active denial or unpaid entitlement blocks recovery.
4. Run `python acquisition.py --review SOURCE --manifest PLAN --store STORE --approval APPROVAL`. The review records the attempt, reviewer, time and new approval hash and clears only that hold. It issues no request and leaves cumulative charges and prior attempts intact. Resume the same approved batch using the fresh approval. Further denials create new holds.
5. Retry-After windows over 60 seconds stop dispatch for later resumption. The runner journals windows through one day. A larger or unparseable window suspends the source for review. Keep the provider's minimum delay throughout. Lost state, stale approval, conflicting accounting, missing rights and an exhausted budget require custodian resolution.

### Private candidate evidence

Receipts use schema version 3. Each binds the canonical route, instrument and job, plan, implementation, source identity, source grant, approval, input bytes, normalized rows and immutable Parquet object by digest. Private partitions under candidate-v3 use source, starting date and stable instrument digest. Typed UTC/date columns retain both bounds on multi-session requests and per-row candle or publication instants when supplied. Native fields remain in the versioned payload. SQLite journals attempts and indexes immutable receipt files. Restarts verify cached bytes, rows and Parquet before reuse.

Only complete, strictly validated candle envelopes and exact numeric same-day India VIX CSVs are eligible for raw retention under the source grant. An explicit retain_quarantine permission can preserve a rejected numeric VIX CSV. Other raw evidence is digest-only. The receipt flags reproducibility and blocks research admission for every candidate. Immutable retained raw objects live under raw-v3 in private custody. Preserve original rights documents, approvals and hash-addressed evidence with the registered store. Authenticating originals, provenance and time semantics remains an independent gate before any future warehouse ingestion.

### Four-year planning demand and funding gap

The offline 2022–2025 cash calendar has 992 sessions and 54 V3 windows per stable identity and native interval, including separate probe and boundary jobs. For all 50 constituents this gives 99,200 single-session jobs or 5,400 grouped jobs at both 1m and 5m. One interval alone needs 2,700 grouped jobs. Actual historical membership changes and dated identity boundaries can add windows. The custodian-reported 37,192,461 bytes divided by 120 prior index requests gives about 310 kB/request. Applying that blended average to the grouped constituent estimate gives **1.67 GB** for the first pass. Instrument volumes, window lengths and response formats differ. This extrapolation is for capacity planning only.

| Additional product scope | First-pass operations over four years | Illustrative bytes before retry |
|---|---:|---:|
| VIX native 1m and 5m, and independent daily VIX | 108 grouped + 992 daily | 33.5 MB at index average, plus 49.6 MB at an assumed 50 kB/daily file |
| Exchange session timings and NSE daily derivatives | 992 + 992 | About 2 MB at 2 kB/timings response and 992 MB at 1 MB/ZIP. An individual ZIP above 3 MiB will stop. |
| Dated options/futures candles and expiry masters | Per selected session: contracts × intervals. One future and one CE/PE pair at two intervals means 5,952 jobs. Two master kinds per selected expiry add two jobs. | At an assumed 25 kB/single-session candle response the example needs 149 MB. Add measured sizes per master, up to the 3 MiB request ceiling. |
| Dated membership, institutional cash flow and corporate actions | 48 monthly membership snapshots if available, plus up to 992 daily reports each for flows and actions | At an assumed 8 kB/import, about 16.3 MB combined. Monthly snapshots cannot certify intra-month rebalances. |
| Four FRED daily series, macro vintages and release dates | Roughly 4,000 daily jobs. A single as-of selection for each weekly, monthly, quarterly and two annual series adds roughly 281. Plan each extra vintage separately. Each CPI/GDP release-day query adds one job. | At an assumed 2 kB/job, about 8.6 MB before additional vintages, release queries and retries. Provider calendars differ. |
| WDI and dated RBI/NSE releases | Up to eight annual indicator archives. One import per available, permitted, date-matched RBI or NSE feed snapshot. | 2 kB per WDI archive and 16 kB per feed snapshot are planning assumptions. General news, gold and unimplemented products have no executable allocation. |

Each operation can reserve up to 3 MiB + 1 byte or 128 KiB + 1 byte depending on route, and remote jobs can consume three attempts. Imported archives consume one operation per read. Prices above use decimal MB/GB; hard limits use bytes. Dry-run emits uncapped demand alongside plan-capped figures. Neither is available credit. At most 1,680 operations and 164,134,131 bytes (156.53 MiB) remain after the documented warehouse floor alone. Earlier pilot totals, warehouse reference traffic and unsettled charges can lower both figures. The full inventory is **BLOCKED**. Any proposed extension must specify the authentic opening balance, exact revised cumulative ceiling, dated membership, measured pilot payload distributions, rights and phase disposition for independent architecture/budget review. For review, a constituent-only first pass implies a cumulative minimum of 5,520 operations including the warehouse floor and about 1.71 GB on the index-byte assumption. Add actual earlier pilots, the other approved datasets and retry headroom before choosing an extension. This estimate grants zero additional operations. The current runner enforces the frozen caps.
