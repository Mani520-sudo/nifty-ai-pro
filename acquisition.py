"""Plan or run a reviewed acquisition pilot from a private personal laptop."""
import argparse
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from decimal import DecimalException
import csv
from getpass import getpass
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import re

from acquire import publish
from acquisition_adapters import DATASETS, DOWNLOADS, IMPORTS, SUPPORTED, make_job, normalize, verify_master
from acquisition_budget import AccountBudget, LIFETIME, limits
from acquisition_json import fetch_json
from acquisition_storage import write_candidates
from coverage_pilot import hidden_token
from pilot_budget import Stop, digest, encoded, exclusive, now
from warehouse_fetch import Journal, authorized, fetch
from warehouse_plan import CAPS, EMBARGO, SEALED_START, START, calendar_day, split

HERE = Path(__file__).resolve().parent
ENGINE = ('acquisition.py', 'acquisition_adapters.py', 'acquisition_fo.py', 'acquisition_budget.py', 'acquisition_json.py', 'acquisition_storage.py', 'acquire.py', 'coverage_pilot.py',
          'pilot_budget.py', 'pilot_sessions.py', 'warehouse_plan.py', 'warehouse_fetch.py',
          'warehouse_store.py', 'quality.py', 'requirements.lock', 'requirements-acquisition.txt')


def prepare(manifest, root, *, account=None):
    if set(manifest) - {'jobs','schedules','limits'} or not isinstance(manifest.get('jobs',[]),list):
        raise ValueError('invalid plan')
    specs = list(manifest.get('jobs',[]))
    for schedule in manifest.get('schedules',[]):
        if set(schedule) != {'from','through','cadence','template'}:
            raise ValueError('invalid schedule')
        first,last = (date.fromisoformat(schedule[k]) for k in ('from','through'))
        cadence, template = schedule['cadence'], schedule['template']
        if (not START<=first<=last<SEALED_START or cadence not in ('daily','cash_sessions','cash_months','year_ends')
                or 'day' in template or 'through' in template or 'archive_sha256' in template):
            raise ValueError('invalid historical range, cadence or download template')
        if cadence=='cash_months' and (template.get('dataset') not in ('constituent','india_vix') or 'minutes' not in template):
            raise ValueError('cash_months requires a V3 candle template')
        window = None
        for offset in range((last-first).days+1):
            day = first + timedelta(days=offset)
            if cadence in ('cash_sessions','cash_months') and not calendar_day(day)['windows']:
                continue
            if cadence=='year_ends' and (day.month,day.day)!=(12,31):
                continue
            if cadence=='cash_months':
                group = (day.year,day.month,split(day),day in EMBARGO)
                if window==group and day not in EMBARGO:
                    specs[-1]['through'] = str(day)
                    continue
                window = group
            specs.append(dict(template,day=str(day)))
            if len(specs)>50000:
                raise ValueError('plan exceeds 50000 dated jobs')
    if not 1 <= len(specs) <= 50000:
        raise ValueError('plan needs 1 to 50000 dated jobs')
    jobs = [make_job(spec) for spec in specs]
    identities = set()
    archives = set()
    for job,spec in zip(jobs,specs):
        # A new archive digest or changed master cannot duplicate a logical observation.
        for offset in range(((job.through or job.day)-job.day).days+1):
            day = job.day+timedelta(days=offset)
            identity = (job.dataset,job.source,job.instrument,job.minutes,day,job.vintage)
            if identity in identities:
                raise ValueError('duplicate or overlapping logical job')
            identities.add(identity)
        if 'archive_sha256' in spec:
            sha = spec['archive_sha256']
            if sha in archives:
                raise ValueError('ambiguous reuse of archive bytes')
            archives.add(sha)
    if not root.is_absolute() or root.resolve() != root or root.is_relative_to(HERE):
        raise ValueError('use an absolute private store outside the checkout')
    account = account or Path.home()/'.local/state/nifty-acquisition'
    if account.resolve()!=account or account.is_relative_to(root) or root.is_relative_to(account):
        raise ValueError('private store and account budget must be separate')
    plan = dict(schema=3, manifest={'jobs':specs}, store=str(root), account=str(account),
                limits=limits(manifest.get('limits',LIFETIME)), caps=CAPS,
                routes=[j.url for j in jobs], engine={f:digest((HERE/f).read_bytes()) for f in ENGINE})
    return plan, jobs


def check_permission(doc, plan_id, source, scope):
    approval_id = authorized(doc, plan_id, source)
    permission = doc['permissions'][source]
    if (permission.get('scope_sha256') != scope
            or not isinstance(permission.get('rights_id'), str) or not permission['rights_id'].strip()
            or any(permission.get(k) is not True for k in (
                'entitlement', 'retention', 'personal_research', 'coverage', 'timestamp_semantics'))):
        raise Stop('reviewed entitlement, rights, coverage and timestamp evidence required')
    return approval_id


def source_scopes(jobs):
    scopes = {}
    for job in jobs:
        scopes.setdefault(job.source,[]).append([job.dataset,job.key,job.url])
    return {source:digest(encoded(entries)) for source,entries in scopes.items()}


def response_limit(job):
    return CAPS['candle_response_bytes' if job.source=='upstox' or job.dataset=='oi_volume' else 'reference_response_bytes']


class PilotLedger(Journal):
    """Share warehouse reservation, retry, denial and byte accounting. Isolate pilot state."""
    def __init__(self, root, plan, jobs, permissions, account):
        self.root = root
        self.engine_sha256 = digest(encoded(plan["engine"]))
        self.id = digest(encoded(plan))
        self.allowed = {j.key:j for j in jobs}
        self.permissions = permissions
        self.account, self.limits = account, plan['limits']
        self.charges = {}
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
        self.conn.execute('ATTACH DATABASE ? AS account',(str(Path(plan['account'])/'usage.sqlite'),))
        if self.conn.execute('SELECT id FROM registration').fetchall() != [(self.id,)]:
            self.close()
            raise Stop('ledger identity mismatch')

    def check(self, job):
        if self.allowed.get(job.key) != job:
            raise Stop('unregistered route')

    def reserve(self, job, sleep, approval_check):
        self.check(job)
        self.require_source_open(job.source)
        attempts,used = self.totals()
        previous, = self.conn.execute('SELECT count(*) FROM attempts WHERE job=?',(job.key,)).fetchone()
        allowance = min(response_limit(job),CAPS['response_bytes']-used)
        if attempts>=CAPS['attempts'] or previous>=CAPS['per_job_attempts'] or allowance<=0:
            raise Stop('pilot attempt or byte budget exhausted')
        last, = self.conn.execute('SELECT coalesce(max(sent),0) FROM attempts').fetchone()
        retry_at, = self.conn.execute('SELECT coalesce(max(retry_at),0) FROM attempts WHERE source=?',(job.source,)).fetchone()
        wait = max(last+1,retry_at)-time.time()
        if wait>60:
            raise Stop('provider retry window still active')
        if wait>0:
            sleep(wait)
        approval_id = approval_check()
        reservation = self.account.reserve(self.id,self.limits,response_limit(job)+1,job.source)
        with self.conn:
            ident = self.conn.execute("""INSERT INTO attempts(job,source,sent,bytes,state,approval_sha256)
                VALUES (?,?,?,?,'interrupted',?)""",(job.key,job.source,time.time(),allowance,approval_id)).lastrowid
        self.charges[ident] = reservation
        return ident,allowance,previous+1

    def finish(self, ident, state, code, size, retry_at=0):
        if retry_at and retry_at-datetime.now(timezone.utc).timestamp()>86400:
            self.finish(ident,'invalid',code,size)
            raise Stop('provider retry window requires review')
        if state in ('denied','invalid'):
            # Commit both journals together so a crash cannot clear or strand a denial.
            with self.conn:
                self.conn.execute('INSERT INTO account.holds SELECT source,?,id FROM attempts WHERE id=?',(self.id,ident))
                self.conn.execute('UPDATE attempts SET state=?,status=?,bytes=?,retry_at=?,finished=? WHERE id=?',
                                  (state,code,size,retry_at,datetime.now(timezone.utc).timestamp(),ident))
        elif retry_at:
            with self.conn:
                self.conn.execute("""INSERT INTO account.cooldowns SELECT source,?,? FROM attempts WHERE id=?
                    ON CONFLICT(source) DO UPDATE SET plan=excluded.plan,until=excluded.until WHERE excluded.until>until""",
                    (self.id,retry_at,ident))
                super().finish(ident,state,code,size,retry_at)
        else:
            super().finish(ident,state,code,size,retry_at)
        if state!='interrupted':
            self.account.settle(self.charges.pop(ident),size)

    def receipt(self, job):
        self.check(job)
        row = self.conn.execute('SELECT receipt,receipt_hash FROM records WHERE job=?', (job.key,)).fetchone()
        if row:
            receipt = json.loads(row[0])
            if (digest(row[0]) != row[1] or receipt['job'] != job.key
                    or receipt['plan'] != self.id or receipt['url'] != job.url):
                raise Stop('stored receipt integrity failure')
            path = self.root/'receipts-v3'/(job.key+'.json')
            if not path.exists():
                publish(path,row[0])
            if path.read_bytes()!=row[0]:
                raise Stop('immutable receipt mismatch')
            return receipt
        if self.job_outcome(job) == 'stored':
            raise Stop('missing stored evidence')
        return None

    def raw(self, receipt):
        body, rows = self.conn.execute('SELECT body,rows FROM records WHERE job=?',
                                       (receipt['job'],)).fetchone()
        if digest(body) != receipt['stored_sha256'] or digest(rows) != receipt['rows_sha256']:
            raise Stop('stored evidence checksum mismatch')
        if body:
            path = self.root/'raw-v3'/receipt['source']/receipt['stored_sha256']
            if not path.is_file() or digest(path.read_bytes())!=receipt['stored_sha256']:
                raise Stop('immutable raw checksum mismatch')
        artifact = receipt['parquet']
        if artifact:
            path = self.root/artifact['path']
            if not path.is_file() or digest(path.read_bytes())!=artifact['sha256']:
                raise Stop('candidate Parquet checksum mismatch')
        return body

    def store(self, job, raw, received):
        self.check(job)
        try:
            rows = normalize(job, raw)
            status = 'candidate'
        except (TypeError, ValueError, AttributeError, KeyError, IndexError, DecimalException, csv.Error, OverflowError, RecursionError):
            rows = []
            status = 'quarantine'
        data = encoded(rows)
        body = b''
        # Only exact day-matched, numeric VIX CSVs can be retained after rejection.
        # Unknown text, credentials, additional columns and mixed dates fail closed.
        if (job.source=='nse' and job.dataset=='india_vix' and
                (status=='candidate' or self.permissions[job.source].get('retain_quarantine') is True)):
            header = b'Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value'
            lines = raw.splitlines()
            pattern = b'India VIX,'+job.day.strftime('%d-%m-%Y').encode()+rb'(?:,-?[0-9]{1,12}(?:\.[0-9]{1,6})?){4}'
            if (len(lines)>1 and lines[0]==header
                    and all(re.fullmatch(pattern,line) for line in lines[1:])):
                body = raw
        if status=='candidate' and job.minutes:
            payload = json.loads(raw)
            if (set(payload)=={'status','data'} and set(payload['data'])=={'candles'}
                    and not re.search(rb'\\',raw)):
                # Only validated numeric candle arrays, fixed grid timestamps and the success envelope.
                body = raw
        receipt = dict(schema_version=3, research_admission='BLOCKED', job=job.key, url=job.url, instrument=job.instrument, dataset=job.dataset,
                       partition=split(job.day), source=job.source, status=status, plan=self.id,
                       received_utc=received, first_known_utc=received,
                       observation_period=str(job.day), observation_end=str(job.through or job.day),
                       as_of_date=str(job.vintage) if job.vintage else None,
                       vintage_date=rows[0].get('vintage') if rows else None, first_available_utc=None,
                       engine_sha256=self.engine_sha256, source_sha256=digest(encoded([job.source,job.url])),
                       rights_sha256=digest(encoded(self.permissions[job.source])),
                       published_utc=job.published_utc, raw_reproducible_from_store=bool(body),
                       rights_id=self.permissions[job.source]['rights_id'],
                       sha256=digest(raw), stored_sha256=digest(body), rows_sha256=digest(data))
        receipt['approval_sha256'] = self.approval_digest
        if body:
            publish(self.root/'raw-v3'/job.source/receipt['stored_sha256'],body)
        receipt['parquet'] = write_candidates(self.root,receipt,rows)
        record = encoded(receipt)
        with self.conn:
            self.conn.execute('INSERT INTO records VALUES (?,?,?,?,?)', (job.key, record, digest(record), body, data))
        publish(self.root/'receipts-v3'/(job.key+'.json'),record)


def evidence_file(directory, sha):
    if directory is None or not isinstance(sha,str) or not re.fullmatch('[a-f0-9]{64}',sha):
        raise Stop('reviewed private evidence digest required')
    Journal.require_private_owner(directory)
    path = directory/sha
    if path.is_symlink() or not path.is_file():
        raise Stop('expected a regular file in private evidence custody')
    return path


def read_evidence(directory, sha):
    with evidence_file(directory,sha).open('rb') as stream:
        data = stream.read(131073)
    if len(data)>131072 or digest(data)!=sha:
        raise Stop('reviewed evidence checksum or size mismatch')
    return data


def review_source(root, plan, jobs, source, approval, evidence_dir):
    scope = source_scopes(jobs)[source]
    approval_id = check_permission(approval,digest(encoded(plan)),source,scope)
    Journal.require_private_owner(root)
    if not Journal.anchor(root).is_file() or not Journal.anchor(Path(plan['account'])).is_file():
        raise Stop('original registration required for review')
    with exclusive(root), closing(AccountBudget(Path(plan['account']))) as account, closing(
            PilotLedger(root,plan,jobs,approval['permissions'],account)) as ledger:
        block = ledger.blocker(source)
        if not block or datetime.fromisoformat(approval['issued_utc']).timestamp() <= block[1]:
            raise Stop('new approval issued after pending attempt required')
        recovery = approval['recovery']
        state,code = ledger.conn.execute('SELECT state,status FROM attempts WHERE id=?',(block[0],)).fetchone()
        if state=='denied' or code in (429,500,502,503,504):
            if recovery.get('provider_access_restored') is not True:
                raise Stop('provider reauthorization required for a denial')
            read_evidence(evidence_dir,recovery.get('provider_evidence_sha256'))
        if datetime.fromisoformat(recovery['reviewed_utc'])>datetime.fromisoformat(approval['issued_utc']):
            raise Stop('approval issuance must follow independent review')
        # Retain only the approval digest and reviewed identifiers in the journal.
        # Journal.review commits its review row and this pending attached-DB write together.
        try:
            ledger.conn.execute('DELETE FROM account.holds WHERE source=? AND plan=? AND attempt=?',(source,ledger.id,block[0]))
            ledger.review(source,approval)
        except BaseException:
            ledger.conn.rollback()
            raise
        return dict(source=source,attempt_id=block[0],approval_sha256=approval_id)


def collect_source(root, plan, jobs, source, approval, *, selected, scope, archive_dir=None,
                   opener=None, sleep=None, token_reader=hidden_token, fred_key_reader=None):
    fingerprint = digest(encoded(plan))
    check_permission(approval, fingerprint, source, scope)
    Journal.require_private_owner(root)
    result = []
    token = None
    with exclusive(root), closing(AccountBudget(Path(plan['account']))) as account, closing(
            PilotLedger(root, plan, jobs, approval['permissions'], account)) as ledger:
        ledger.approval_digest = digest(encoded(approval))
        prior = ledger.conn.execute('SELECT r.reviewed_utc FROM reviews r JOIN attempts a ON a.id=r.attempt_id WHERE a.source=? ORDER BY a.id DESC LIMIT 1',(source,)).fetchone()
        if prior and datetime.fromisoformat(approval['issued_utc']) < datetime.fromisoformat(prior[0]):
            raise Stop('approval predates source recovery')
        ledger.require_source_open(source)
        account.require_open(source)
        balance = approval.get('opening_balance')
        if not isinstance(balance,dict) or not {'warehouse','earlier_pilots'}<=balance.keys():
            raise Stop('reviewed opening balance required')
        for name in ('warehouse','earlier_pilots'):
            statement = json.loads(read_evidence(archive_dir,balance[name]['evidence_sha256']))
            if (statement.get('scope')!=name or any(statement.get(k)!=balance[name][k] for k in ('operations','bytes'))
                    or not re.fullmatch('[a-f0-9]{64}',statement.get('source_evidence_sha256',''))):
                raise Stop('prior usage differs from reviewed private summary')
        account.reconcile(balance,ledger.approval_digest)
        for spec, job in zip(plan['manifest']['jobs'], jobs, strict=True):
            if job.source != source or job.key not in selected:
                continue
            check = lambda: check_permission(approval, fingerprint, job.source, scope)
            check()
            if 'publication_sha256' in spec:
                evidence = json.loads(read_evidence(archive_dir,spec['publication_sha256']))
                if (not evidence.get('source_reference') or any(evidence.get(k)!=spec[k]
                        for k in ('instrument','day','vintage','published_utc'))):
                    raise Stop('publication evidence differs from approved observation')
            if 'master_sha256' in spec:
                if archive_dir is None:
                    raise Stop('dated identity evidence required')
                evidence = read_evidence(archive_dir,spec['master_sha256'])
                verify_master(spec, evidence)
            if 'archive_sha256' in spec:
                receipt = ledger.receipt(job)
                if receipt:
                    ledger.raw(receipt)
                    state = 'cached'
                else:
                    if archive_dir is None:
                        raise Stop('reviewed archive directory required')
                    with evidence_file(archive_dir,spec['archive_sha256']).open('rb') as stream:
                        check()
                        cap = response_limit(job)
                        ident = account.reserve(fingerprint,plan['limits'],cap+1,source)
                        body = stream.read(cap+1)
                        account.settle(ident,len(body))
                    if len(body)>cap or digest(body)!=spec['archive_sha256']:
                        raise Stop('public archive exceeds cap or differs from reviewed bytes')
                    ledger.store(job, body, now())
                    state = 'imported'
                result.append(dict(job=job.key, transport=state, quality=ledger.receipt(job)['status']))
                continue
            if job.source == 'upstox' and token is None and not ledger.receipt(job):
                ledger.require_source_open(job.source)
                token = token_reader()
            opts = dict(opener=opener, **({'sleep':sleep} if sleep else {}))
            if job.dataset in ('contract_master','oi_volume','sessions') or job.source in ('worldbank','fred'):
                if job.source=='fred' and token is None and not ledger.receipt(job):
                    if fred_key_reader is None and not sys.stdin.isatty():
                        raise Stop('private terminal required for FRED key')
                    token = fred_key_reader() if fred_key_reader else getpass('FRED API key: ')
                state = fetch_json(ledger,job,token,check,**opts)
            else:
                state = fetch(ledger, job, token, approval_check=check, **opts)
            receipt = ledger.receipt(job)
            result.append(dict(job=job.key, transport=state, quality=receipt['status'] if receipt else 'missing'))
    return result


def collect(root, plan, jobs, approval, *, batch=None, **options):
    # Reconstruct trusted routes before passing any credential to a transport.
    if (str(root)!=plan['store'] or jobs != [make_job(s) for s in plan['manifest']['jobs']]
            or [j.url for j in jobs]!=plan['routes']):
        raise Stop('collection outside registered routes')
    if batch is not None and not 0 <= batch < (len(jobs)+7)//8:
        raise Stop('batch outside plan')
    if len(jobs)>8:
        single_batch = type(approval.get('approved_batch')) is int and approval['approved_batch']==batch
        if not single_batch:
            raise Stop('large plans require one independently approved eight-job batch')
    selected = jobs if batch is None else jobs[8*batch:8*(batch+1)]
    scopes = source_scopes(jobs)
    sources = list(dict.fromkeys(j.source for j in selected))
    results = []
    for source in sources:
        try:
            results.extend(collect_source(root, plan, jobs, source, approval, selected={j.key for j in selected},
                                          scope=scopes[source], **options))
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
    mode.add_argument('--review',metavar='SOURCE')
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--store', type=Path)
    parser.add_argument('--approval', type=Path)
    parser.add_argument('--batch', type=int, help='zero-based eight-job batch in the reviewed plan')
    args = parser.parse_args()
    if args.dry_run and not any((args.manifest, args.store, args.approval)):
        print(json.dumps([dict(dataset=d, adapter=d in SUPPORTED, download=d in DOWNLOADS,
                               archive_import=d in IMPORTS, acquisition='BLOCKED') for d in DATASETS], indent=2))
        return 0
    if not args.store or not args.manifest:
        parser.error('manifest and private store path required')
    plan, jobs = prepare(json.loads(args.manifest.read_bytes()), args.store)
    if args.dry_run:
        remote = [j for spec,j in zip(plan['manifest']['jobs'],jobs) if 'archive_sha256' not in spec]
        transfer = sum(3*(1+response_limit(j)) for j in remote)
        imports = sum(response_limit(j)+1 for spec,j in zip(plan['manifest']['jobs'],jobs) if 'archive_sha256' in spec)
        print(json.dumps(dict(plan=plan, plan_sha256=digest(encoded(plan)), source_scopes=source_scopes(jobs),
                              batches=(len(jobs)+7)//8, first_pass_operations=len(jobs),
                              worst_case_operations=len(jobs)+2*len(remote), uncapped_transfer_bytes=transfer,
                              uncapped_import_bytes=imports, reconciled_available_budget=None,
                              max_attempts=min(3*len(remote),plan['limits']['operations']),
                              max_transfer_bytes=min(transfer,plan['limits']['bytes']),
                              max_import_bytes=min(imports,plan['limits']['bytes'])), indent=2))
        return 0
    if not args.approval or os.environ.get('CODEX_ENVIRONMENT_ID') or os.environ.get('CODEX_CI'):
        raise Stop('collection requires personal laptop and independent approval')
    os.umask(0o077)
    args.approval = args.approval.absolute()
    approval = json.loads(args.approval.read_bytes())
    if args.review:
        print(json.dumps(review_source(args.store,plan,jobs,args.review,approval,args.approval.parent)))
        return 0
    result = collect(args.store, plan, jobs, approval, batch=args.batch, archive_dir=args.approval.parent)
    print(json.dumps(result, indent=2))
    return int(any(r['quality'] != 'candidate' for r in result))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Stop as exc:
        sys.exit(str(exc))
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, DecimalException):
        sys.exit('Acquisition stopped. Check private inputs and registration locally.')
