"""v1.2 candidate integration with the existing normalized candidate store.

The production entry point is intentionally disabled pending actual custody,
rights and independent deployment review. Only fixture transport is exposed.
"""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import time

from acquisition import PilotLedger, check_permission, prepare, source_scopes
from forward_budget import Blocked, BYTES, JOBS, OPERATIONS, RESERVATION
from forward_replay import FixtureOpener, TOKEN
from pilot_budget import digest, encoded, exclusive
from warehouse_fetch import Journal, fetch

HERE = Path(__file__).resolve().parent
EXTRA_ENGINE = ('forward_budget.py','forward_replay.py','forward_runner.py')


def forward_plan(root, account):
    """Exact pilot scope; no caller-supplied URLs, jobs or budget."""
    manifest = {'jobs':[{'dataset':'india_vix','day':day,'minutes':m}
                        for day,m in sorted(JOBS)],
                'limits':{'operations':OPERATIONS,'bytes':BYTES}}
    plan,jobs = prepare(manifest,root,account=account)
    plan['schema'] = 4
    plan['policy'] = 'v1.2-candidate-not-effective'
    plan['engine'].update({p:digest((HERE/p).read_bytes()) for p in EXTRA_ENGINE})
    return plan,jobs


class ForwardPilotLedger(PilotLedger):
    """Reuse strict normalization, candidate receipts and immutable storage."""
    def __init__(self, root, plan, jobs, permissions, budget):
        super().__init__(root,plan,jobs,permissions,budget)
        self.budget = budget

    def reserve(self, job, sleep, approval_check):
        self.check(job)
        self.require_source_open(job.source)
        previous, = self.conn.execute('SELECT count(*) FROM attempts WHERE job=?',(job.key,)).fetchone()
        if previous >= 3:
            raise Blocked('job exhausted')
        if self.receipt(job):
            raise Blocked('job already recorded')
        # No I/O until approval has been rechecked and the witness committed.
        if approval_check is None:
            raise Blocked('approval recheck required')
        approval_id = approval_check()
        reservation = self.budget.reserve(str(job.day),job.minutes)
        with self.conn:
            ident = self.conn.execute("""INSERT INTO attempts(job,source,sent,bytes,state,approval_sha256)
                VALUES (?,?,?,?,'interrupted',?)""",(job.key,job.source,time.time(),RESERVATION,approval_id)).lastrowid
        self.charges[ident] = reservation
        return ident,RESERVATION-1,previous+1

    def reserve_probe_byte(self, ident):
        return ident in self.charges

    def finish(self, ident, state, code, size, retry_at=0):
        if ident not in self.charges:
            raise Blocked('unknown reservation')
        if state == 'interrupted':
            # Preserve pessimistic account charge. Subsequent dispatch stops.
            return
        # Persist receipt/outcome before releasing the account reservation.
        # A crash between commits leaves a pending account reservation.
        Journal.finish(self,ident,state,code,size,retry_at)
        jobkey, = self.conn.execute('SELECT job FROM attempts WHERE id=?',(ident,)).fetchone()
        receipt = self.receipt(self.allowed[jobkey]) if state == 'stored' else None
        outcome = 'success' if receipt and receipt['status']=='candidate' else 'blocked'
        self.budget.finish(self.charges.pop(ident),outcome,size)
        if outcome == 'blocked':
            raise Blocked('noncandidate or failed response; tranche stopped')


def fixture_collect(root, account, budget, approval, responses):
    """Full candidate pipeline with fixed fixture token and in-memory replies.

    No real credential or arbitrary transport parameter is accepted.
    """
    plan,jobs = forward_plan(root,account)
    if budget.budget.path.resolve() != (account/'usage.sqlite').resolve():
        raise Blocked('account path mismatch')
    fingerprint = digest(encoded(plan))
    scope = source_scopes(jobs)['upstox']
    check = lambda: check_permission(approval,fingerprint,'upstox',scope)
    check()
    budget.totals()  # verifies fixture identity and witness before store registration
    Journal.require_private_owner(root)
    results = []
    with exclusive(root), closing(ForwardPilotLedger(root,plan,jobs,approval['permissions']['upstox'] and approval['permissions'],budget)) as ledger:
        ledger.approval_digest = digest(encoded(approval))
        for job in jobs:
            if job.key not in responses:
                continue
            code, body = responses[job.key]
            check()
            state = fetch(ledger,job,TOKEN,opener=FixtureOpener(job,code,body),
                          sleep=lambda _: None,approval_check=check)
            receipt = ledger.receipt(job)
            results.append({'job':job.key,'transport':state,'quality':receipt['status'],
                            'research_admission':receipt['research_admission']})
    return results


def production_collect(*args, **kwargs):
    """Explicit fail-closed entry point; no production dispatch implementation."""
    raise Blocked('v1.2 production activation not authorized; custody and review pending')
