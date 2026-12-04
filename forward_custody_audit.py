"""Read-only evaluator control-ledger audit. Run as the original evaluator.
Outputs aggregate request metadata, never candle data, credentials or approval text.
Does not authorize use, create registration, or modify any control state.
"""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import stat

ROOT = Path('/var/lib/nifty-evaluator/warehouse-app/data/warehouse-v1')
APPROVAL = ROOT.parent/'warehouse-approval.json'


def digest(data):
    return sha256(data).hexdigest()


def read_small(path, cap=8*1024*1024):
    if path.is_symlink() or not path.is_file():
        raise ValueError('missing or nonregular control file')
    with path.open('rb') as stream:
        data = stream.read(cap+1)
    if len(data)>cap:
        raise ValueError('control file exceeds audit bound')
    return data


def audit(root=ROOT, approval=APPROVAL):
    report = dict(status='EVIDENCE_ONLY_NOT_APPROVAL',
                  effective_additional_operations=0)
    try:
        uid = os.geteuid()
        for folder in (root,root/'sealed'):
            info = folder.stat()
            if folder.resolve()!=folder or info.st_uid!=uid or stat.S_IMODE(info.st_mode)!=0o700:
                raise ValueError('custody mismatch')
        marker = read_small(root/'sealed/registration.json')
        anchor = read_small(root.with_name('.'+root.name+'.registration-id'),4096)
        path = root/'sealed/requests.sqlite'
        if path.is_symlink() or not path.is_file():
            raise ValueError('missing original database')
        # Do not instantiate Journal, which opens a writable database.
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('BEGIN')
            reg = db.execute('SELECT fingerprint,ledger_id,evaluator_uid FROM registration').fetchall()
            report['registration_matches'] = reg == [(digest(marker),anchor.decode(),uid)]
            count, used = db.execute('SELECT count(*),coalesce(sum(bytes),0) FROM attempts').fetchone()
            report['recorded_operations'] = count
            report['recorded_bytes'] = used
            report['recorded_by_source_and_state'] = [
                dict(source=source,state=state,http_status=code,operations=n,bytes=b)
                for source,state,code,n,b in db.execute(
                    'SELECT source,state,status,count(*),coalesce(sum(bytes),0) FROM attempts GROUP BY source,state,status ORDER BY source,state,status')
            ]
            report['unresolved_denial_or_invalid'] = db.execute(
                """SELECT count(*) FROM attempts a LEFT JOIN reviews r ON r.attempt_id=a.id
                   WHERE a.state IN ('denied','invalid') AND r.attempt_id IS NULL""").fetchone()[0]
            report['interrupted_attempts'] = db.execute(
                "SELECT count(*) FROM attempts WHERE state='interrupted'").fetchone()[0]
            report['credential_error_attempts'] = db.execute(
                "SELECT count(*) FROM attempts WHERE state='credential'").fetchone()[0]
            report['future_retry_windows'] = db.execute(
                "SELECT count(*) FROM attempts WHERE retry_at>strftime('%s','now')+0").fetchone()[0]
            report['missing_approval_digest_attempts'] = db.execute(
                'SELECT count(*) FROM attempts WHERE approval_sha256 IS NULL').fetchone()[0]
            report['receipt_index_count'] = db.execute('SELECT count(*) FROM receipt_index').fetchone()[0]
            report['recorded_recovery_reviews'] = db.execute('SELECT count(*) FROM reviews').fetchone()[0]
            # Digest of accounting-only rows, no market observations or secrets.
            h = sha256()
            for row in db.execute('SELECT id,source,sent,bytes,state,status,retry_at,finished,approval_sha256 FROM attempts ORDER BY id'):
                h.update(json.dumps(row,separators=(',',':'),allow_nan=False).encode()+b'\n')
            report['accounting_rows_sha256'] = h.hexdigest()
            report['original_approval_present'] = approval.is_file() and not approval.is_symlink()
            if report['original_approval_present']:
                try:
                    doc = json.loads(read_small(approval,131072))
                    canonical = json.dumps(doc,sort_keys=True,indent=2,allow_nan=False).encode()
                    approval_hash = digest(canonical)
                    report['approval_matches_plan'] = doc.get('plan_sha256')==digest(marker)
                    report['approval_digest_matching_attempts'] = db.execute(
                        'SELECT count(*) FROM attempts WHERE approval_sha256=?',(approval_hash,)).fetchone()[0]
                    report['approval_claims_independence'] = doc.get('independent_review_approved') is True
                    report['approval_claims_zero_incremental_cost'] = type(doc.get('incremental_inr')) is int and doc['incremental_inr']==0
                    report['approval_canonical_sha256'] = approval_hash
                except (OSError,ValueError,TypeError,AttributeError):
                    report['approval_readable'] = False
            report['independent_approval_authenticity'] = 'NOT_ESTABLISHED'
            report['legacy_lifetime_usage'] = 'UNKNOWN'
            report['scope'] = 'original protected warehouse accounting only; not all historical usage'
    except (OSError,sqlite3.Error,ValueError,TypeError):
        report['status'] = 'BLOCKED_CONTROL_EVIDENCE_UNAVAILABLE_OR_INVALID'
    return report


if __name__ == '__main__':
    print(json.dumps(audit(),indent=2))
