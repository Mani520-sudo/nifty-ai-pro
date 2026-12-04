# Consolidated historical acquisition

Install Python 3.12 dependencies on the personal laptop with `python -m pip install -r requirements-acquisition.txt`. Use `python acquisition.py --dry-run` to list all 24 dataset decisions and their download/import capabilities. The workflow uses no paid services by default.

## Plan once and resume by batch

Use an absolute 0700 owner-only store directory outside the checkout. A manifest accepts explicit `jobs`, deterministic `schedules`, or both. Dates are inclusive from 2022-01-01 through 2025-12-31. A schedule supplies `from`, `through`, `cadence` (daily, cash_sessions or year_ends) and a job template. Templates expand in date order after the explicit jobs. Archive imports require individually reviewed hashes. Use the dated membership/contract master applicable to each range.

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

Rerun the same command after interruption. A completed receipt is checked and reused. For a genuinely authorized larger campaign, the independent approval must additionally carry campaign_review.phase_authorized and campaign_review.bulk_scope_approved set to true and a nonempty campaign_review.pilot_review_reference to the actual pilot disposition. That decision binds the complete manifest, budget and product scopes. The same command without --batch processes the approved campaign or resumes it from checkpoints; --batch remains available for bounded subsets. The project currently has no such phase or bulk approval. For one through eight jobs the batch argument is optional. Upstox or FRED credentials are entered privately only when their reviewed HTTP job needs them. No credentials belong in URLs supplied by the user, plan files, reports, or source control.

## Job specifications

Each job specifies dataset and day. HTTP routes are constructed by the adapter. The archive_sha256 field selects a reviewed local response instead of HTTP for the dual-mode entries.

| Dataset | Mode | Additional fields and interpretation |
|---|---|---|
|india_vix|HTTP|No extra fields for NSE daily OHLC. Supply minutes 1 or 5 for the Upstox V3 index route. Index volume has no traded-volume interpretation.|
|constituent|HTTP|NSE_EQ pipe ISIN, minutes 1 or 5, master_sha256. Dated NIFTY membership required.|
|expired_option, expired_future|HTTP|Full dated NSE_FO instrument key, minutes, master_sha256, expiry and lot. Options require CE/PE side and decimal-string strike.|
|contract_master|HTTP or import|kind option or future; day is expiry. Upstox expired contract listing.|
|oi_volume|HTTP or import|format legacy or udiff, reviewed for that session. One NSE daily FO ZIP, filtered to NIFTY index derivatives. Native volume/OI units and dated expiry/strike/side survive normalization.|
|sessions|HTTP or import|Upstox exchange timings for day. Preserve returned NSE windows as candidates. Independent cash calendar still governs candles.|
|membership|Import|archive_sha256 and original captured_utc on the requested IST day; review custody and digest of historical Nifty Indices CSV. Composition snapshot only.|
|macro|HTTP or import|World Bank annual FP.CPI.TOTL.ZG or NY.GDP.MKTP.KD.ZG at Dec 31. FRED/ALFRED series FPCPITOTLZGIND, MKTGDPINA646NWDB, CPIAUCSL or GDPC1 use the observation's period label.|
|fx, crude, global_indices, gold|HTTP or import|FRED DEXINUS, DCOILBRENTEU, SP500/NIKKEI225 or GOLDAMGBD228NLBM respectively. Series-specific coverage and rights may preclude use.|
|event_calendar|HTTP or import|FRED release_id 10 (US CPI) or 53 (US GDP), queried for a specific release day. A release date alone supplies no time of day.|
|institutional_flows, corporate_actions|Import|NSE private dated report. FII/DII cash buy/sell/net in INR crore or ex-date and ISIN. Rebalance history remains a separate requirement.|
|rbi, historical_news, corporate_announcements|Import|Dated official RSS. Preserve publication time and selected metadata. Historical RSS bodies must already be lawfully retained.|
|fixed_option, greeks, historical_quotes, depth, live_news|No dedicated selector|Expired CE/PE candles carry fixed identity. See the source inventory for prospective capture designs and missing archives.|

Place approved archives and reviewed master records beside the approval file under filenames equal to their SHA-256. A master JSON record contains universe ("NIFTY 50"), source_reference, valid_from, valid_through, first_known_utc, dataset, instrument, and applicable expiry, lot, side and strike. The reviewer must substantiate it from authentic dated source records. A derivatives candle job requires a segment schedule compatible with the requested grid.

For FRED series, day always identifies the observation. An optional vintage selects the information set on or after that observation; the default is the observation day. Optional published_utc is the evidenced publication instant for the specific value/revision. Unverified publication stays null. Dates or timestamps crossing into 2026 are rejected. Local receipt and first-known-in-this-store remain separate from all provider dates. A WDI annual observation downloaded today cannot establish the historical vintage. FRED archives omit a series identifier in each observation; the independent reviewer must verify the original query/response association and digest.

## Budgets, custody and recovery

The plan may lower the account ceilings of 1,800 operations and 192 MiB. These are hard cumulative limits across consolidated-runner plans for the same personal OS account. Each network attempt or archive read reserves one operation and a full response plus an EOF probe in a shared SQLite transaction before I/O. The response allowance is 3 MiB for Upstox and FO ZIPs, 128 KiB otherwise. Uncertain reads retain the charge. Known bytes release unused allowance. Cache hits consume zero transfer budget. A plan with less remaining headroom than the next reservation stops early. Metadata/master verification and disk overhead are separate from the transfer cap. For the largest permitted intake, allow space for raw and normalized copies, SQLite journaling and backups. A derivatives ZIP may expand to at most 32 MiB. Measure storage with a small reviewed batch first.

The job ledger enforces bounded retries, retry windows, route identity and integrity. An exclusive store lock protects one plan's checkpoints. A separate account database under `~/.local/state/nifty-acquisition` serializes budget reservations across stores. Back up both stores and both adjacent registration anchors together. Recover a lost registration from its matching backup. These limits cover this runner on one account, with trusted local custody. They cannot account for earlier tools, other OS accounts or provider-side usage.

A successful receipt contains raw and stored hashes, rights ID, plan and approval digests, event period, known publication/vintage fields, and receipt time. Candidate observations stay outside model training. Quarantine defaults to digest-only. The source grant may explicitly set retain_quarantine to true for a malformed VIX price relationship or duplicate VIX observation whose **entire** CSV consists of the exact known header and same-day numeric VIX rows. Other unsafe or unrecognized bytes are excluded. raw_reproducible_from_store explicitly records whether the original bytes can be reconstructed locally.

Existing v1 pilot checkpoints remain auditable with commit 0ffd357. Their plan fingerprints bind the old engine. Use a new reviewed store for schema 2 and reconcile old consumption before allocating new budgets. Never migrate approval files by rewriting digests. Keep the private index warehouse and sealed evaluator partition separate.
