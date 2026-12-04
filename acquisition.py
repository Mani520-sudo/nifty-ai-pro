"""Plan or run a reviewed acquisition pilot from a private personal laptop."""
import argparse
from contextlib import closing
from decimal import DecimalException
import csv
import json
import os
from pathlib import Path
import sqlite3
import sys

from acquire import publish
from acquisition_adapters import DATASETS, FEEDS, SUPPORTED, make_job, normalize, verify_master
from coverage_pilot import hidden_token
from pilot_budget import Stop, digest, encoded, exclusive, now
from warehouse_fetch import Journal, authorized, fetch
from warehouse_plan import CAPS, split

HERE = Path(__file__).resolve().parent
ENGINE = ('acquisition.py', 'acquisition_adapters.py', 'acquire.py', 'coverage_pilot.py',
          'pilot_budget.py', 'pilot_sessions.py', 'warehouse_plan.py', 'warehouse_fetch.py',
          'warehouse_store.py', 'quality.py', 'requirements.lock', 'requirements-acquisition.txt')


def prepare(manifest, root):
    if set(manifest) != {'jobs'} or not isinstance(manifest['jobs'], list) or not 1 <= len(manifest['jobs']) <= 8:
        raise ValueError('plan requires one to eight jobs')
    jobs = [make_job(spec) for spec in manifest['jobs']]
    identities = {(j.source, s.get('archive_sha256', j.url)) for j,s in zip(jobs,manifest['jobs'])}
    if len(identities) != len(jobs):
        raise ValueError('duplicate source route')
    if not root.is_absolute() or root.resolve() != root or root.is_relative_to(HERE):
        raise ValueError('use an absolute private store outside the checkout')
    plan = dict(schema=1, manifest=manifest, store=str(root), caps=CAPS,
                routes=[j.url for j in jobs], engine={f:digest((HERE/f).read_bytes()) for f in ENGINE})
    return plan, jobs


def check_permission(doc, plan_id, source):
    approval_id = authorized(doc, plan_id, source)
    permission = doc['permissions'][source]
    if (not isinstance(permission.get('rights_id'), str) or not permission['rights_id'].strip()
            or any(permission.get(k) is not True for k in (
                'entitlement', 'retention', 'personal_research', 'coverage', 'timestamp_semantics'))):
        raise Stop('reviewed entitlement, rights, coverage and timestamp evidence required')
    return approval_id


class PilotLedger(Journal):
    """Share warehouse reservation, retry, denial and byte accounting. Isolate pilot state."""
    def __init__(self, root, plan, jobs, permissions):
        self.id = digest(encoded(plan))
        self.allowed = {j.key:j for j in jobs}
        self.permissions = permissions
        anchor = self.anchor(root)
        db = root/'pilot.sqlite'
        if not anchor.exists():
            if set(root.iterdir()) != {root/'lock'}:
                raise Stop('new registration requires an empty private store')
            publish(anchor, encoded(plan))
            with closing(sqlite3.connect(db)) as conn:
                conn.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE registration(id TEXT PRIMARY KEY);
                    CREATE TABLE attempts(id INTEGER PRIMARY KEY, job TEXT, source TEXT, sent REAL,
                        bytes INTEGER, state TEXT, status INTEGER, retry_at REAL DEFAULT 0,
                        finished REAL, approval_sha256 TEXT);
                    CREATE TABLE reviews(attempt_id INTEGER PRIMARY KEY,approval_sha256 TEXT,
                        reviewer TEXT,reviewed_utc TEXT);
                    CREATE TABLE records(job TEXT PRIMARY KEY, receipt BLOB, receipt_hash TEXT, body BLOB, rows BLOB);
                """)
                conn.execute('INSERT INTO registration VALUES (?)', (self.id,))
                conn.commit()
        if anchor.read_bytes() != encoded(plan) or not db.is_file():
            raise Stop('registration mismatch or missing checkpoint; restore private backup')
        self.conn = sqlite3.connect(db.as_uri()+'?mode=rw', uri=True)
        if self.conn.execute('SELECT id FROM registration').fetchall() != [(self.id,)]:
            self.close()
            raise Stop('ledger identity mismatch')

    def check(self, job):
        if self.allowed.get(job.key) != job:
            raise Stop('unregistered route')

    def receipt(self, job):
        self.check(job)
        row = self.conn.execute('SELECT receipt,receipt_hash FROM records WHERE job=?', (job.key,)).fetchone()
        if row:
            receipt = json.loads(row[0])
            if (digest(row[0]) != row[1] or receipt['job'] != job.key
                    or receipt['plan'] != self.id or receipt['url'] != job.url):
                raise Stop('stored receipt integrity failure')
            return receipt
        if self.job_outcome(job) == 'stored':
            raise Stop('missing stored evidence')
        return None

    def raw(self, receipt):
        body, rows = self.conn.execute('SELECT body,rows FROM records WHERE job=?',
                                       (receipt['job'],)).fetchone()
        if digest(body) != receipt['stored_sha256'] or digest(rows) != receipt['rows_sha256']:
            raise Stop('stored evidence checksum mismatch')
        return body

    def store(self, job, raw, received):
        self.check(job)
        try:
            rows = normalize(job, raw)
            status = 'candidate'
        except (TypeError, ValueError, AttributeError, KeyError, IndexError, DecimalException, csv.Error, OverflowError):
            rows = []
            status = 'quarantine'
        data = encoded(rows)
        # Only a digest of anomalous input belongs in this development store.
        body = raw if status == 'candidate' and job.dataset not in FEEDS else b''
        receipt = dict(job=job.key, url=job.url, instrument=job.instrument, dataset=job.dataset,
                       partition=split(job.day), source=job.source, status=status, plan=self.id,
                       received_utc=received, first_known_utc=received,
                       rights_id=self.permissions[job.source]['rights_id'],
                       sha256=digest(raw), stored_sha256=digest(body), rows_sha256=digest(data))
        receipt['approval_sha256'] = self.approval_digest
        record = encoded(receipt)
        with self.conn:
            self.conn.execute('INSERT INTO records VALUES (?,?,?,?,?)', (job.key, record, digest(record), body, data))


def collect_source(root, plan, jobs, source, approval, *, archive_dir=None, opener=None, sleep=None, token_reader=hidden_token):
    fingerprint = digest(encoded(plan))
    check_permission(approval, fingerprint, source)
    Journal.require_private_owner(root)
    result = []
    token = None
    with exclusive(root), closing(PilotLedger(root, plan, jobs, approval['permissions'])) as ledger:
        ledger.approval_digest = digest(encoded(approval))
        for spec, job in zip(plan['manifest']['jobs'], jobs, strict=True):
            if job.source != source:
                continue
            check = lambda: check_permission(approval, fingerprint, job.source)
            check()
            if 'master_sha256' in spec:
                if archive_dir is None:
                    raise Stop('dated identity evidence required')
                with (archive_dir/spec['master_sha256']).open('rb') as stream:
                    evidence = stream.read(128*1024+1)
                if len(evidence) > 128*1024:
                    raise Stop('dated identity evidence exceeds size limit')
                verify_master(spec, evidence)
            if 'archive_sha256' in spec:
                receipt = ledger.receipt(job)
                if receipt:
                    ledger.raw(receipt)
                    state = 'cached'
                else:
                    if archive_dir is None:
                        raise Stop('reviewed archive directory required')
                    with (archive_dir/spec['archive_sha256']).open('rb') as stream:
                        body = stream.read(CAPS['reference_response_bytes']+1)
                    if len(body)>CAPS['reference_response_bytes'] or digest(body)!=spec['archive_sha256']:
                        raise Stop('public archive exceeds cap or differs from reviewed bytes')
                    ledger.store(job, body, now())
                    state = 'imported'
                result.append(dict(job=job.key, transport=state, quality=ledger.receipt(job)['status']))
                continue
            if job.source == 'upstox' and token is None and not ledger.receipt(job):
                ledger.require_source_open(job.source)
                token = token_reader()
            state = fetch(ledger, job, token if job.source == 'upstox' else None,
                          approval_check=check, opener=opener, **({'sleep':sleep} if sleep else {}))
            receipt = ledger.receipt(job)
            result.append(dict(job=job.key, transport=state, quality=receipt['status'] if receipt else 'missing'))
    return result


def collect(root, plan, jobs, approval, **options):
    sources = list(dict.fromkeys(j.source for j in jobs))
    results = []
    for source in sources:
        try:
            results.extend(collect_source(root, plan, jobs, source, approval, **options))
        except (Stop, OSError, ValueError, TypeError, KeyError) as exc:
            if len(sources) == 1:
                raise
            results.append(dict(source=source, transport='stopped', quality='blocked',
                                reason=str(exc) if isinstance(exc, Stop) else 'invalid local evidence'))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dry-run', action='store_true')
    mode.add_argument('--collect', action='store_true')
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--store', type=Path)
    parser.add_argument('--approval', type=Path)
    args = parser.parse_args()
    if args.dry_run and not any((args.manifest, args.store, args.approval)):
        print(json.dumps([dict(dataset=d, adapter=d in SUPPORTED, acquisition='BLOCKED') for d in DATASETS], indent=2))
        return 0
    if not args.store or not args.manifest:
        parser.error('manifest and private store path required')
    plan, jobs = prepare(json.loads(args.manifest.read_bytes()), args.store)
    if args.dry_run:
        remote = [j for spec,j in zip(plan['manifest']['jobs'],jobs) if 'archive_sha256' not in spec]
        transfer = sum(3*(1+CAPS['candle_response_bytes' if j.source=='upstox' else 'reference_response_bytes'])
                       for j in remote)
        print(json.dumps(dict(plan=plan, plan_sha256=digest(encoded(plan)), max_attempts=3*len(remote),
                              max_transfer_bytes=transfer, max_import_bytes=(len(jobs)-len(remote))*128*1024), indent=2))
        return 0
    if not args.approval or os.environ.get('CODEX_ENVIRONMENT_ID') or os.environ.get('CODEX_CI'):
        raise Stop('collection requires personal laptop and independent approval')
    os.umask(0o077)
    approval = json.loads(args.approval.read_bytes())
    result = collect(args.store, plan, jobs, approval, archive_dir=args.approval.parent)
    print(json.dumps(result, indent=2))
    return int(any(r['quality'] != 'candidate' for r in result))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Stop as exc:
        sys.exit(str(exc))
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, DecimalException):
        sys.exit('Acquisition stopped. Check private inputs and registration locally.')
