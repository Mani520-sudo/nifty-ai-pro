"""Production VIX runner candidate. Not enabled by this source or this PR.

Requires fixed root-owned activation and approval documents, original
evaluator identity, independently provisioned stores and witness, and
reviewed code installed in root-controlled custody.
"""
from contextlib import closing
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
import os
import stat
import time

from acquisition import check_permission, source_scopes
from coverage_pilot import hidden_token
from forward_budget import Blocked
from forward_runner import ForwardPilotLedger, forward_plan
from forward_production_budget import (
    ACCOUNT, STORE, WITNESS, GATE, APPROVAL, REGISTRATION, READY, ProtectedBudget, ProductionBudget,
    evaluator_uid, protected_parent, read_root_json, require_private,
    production_snapshot, validate_gate,
)
from pilot_budget import digest, encoded, exclusive
from warehouse_fetch import Journal, fetch

HERE = Path(__file__).resolve().parent


def production_plan():
    plan,jobs = forward_plan(STORE,ACCOUNT)
    plan['policy'] = 'v1.2-production-candidate'
    for name in ('forward_production.py','forward_production_budget.py','forward_witness.py','forward_provision.py'):
        plan['engine'][name] = digest((HERE/name).read_bytes())
    return plan,jobs


def verify_code(plan):
    for name,expected in plan['engine'].items():
        path = HERE/name
        protected_parent(path)
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0
                or info.st_mode&0o022 or digest(path.read_bytes())!=expected):
            raise Blocked('reviewed source must be installed in root custody')


class ProductionLedger(ForwardPilotLedger):
    def reserve(self,job,sleep,approval_check):
        last, = self.conn.execute('SELECT coalesce(max(sent),0) FROM attempts').fetchone()
        wait = last+1-time.time()
        if wait>60:
            raise Blocked('clock or pacing requires review')
        if wait>0:
            sleep(wait)
        return super().reserve(job,sleep,approval_check)


def collect():
    # Neither this function nor dry-run provisions or replaces any control file.
    uid = evaluator_uid()
    plan,jobs = production_plan()
    verify_code(plan)
    require_private(ACCOUNT,uid)
    require_private(STORE,uid)
    plan_id = digest(encoded(plan))
    scope = source_scopes(jobs)['upstox']
    approval = read_root_json(APPROVAL)
    approval_id = check_permission(approval,plan_id,'upstox',scope)
    gate = read_root_json(GATE)
    transition_id = validate_gate(gate,plan_id,approval_id,scope,uid,datetime.now(timezone.utc))

    def check():
        for path in (REGISTRATION, READY):
            if read_root_json(path)!={'transition':transition_id,'version':2}:
                raise Blocked('original completed provisioning registration required')
        current = read_root_json(APPROVAL)
        if check_permission(current,plan_id,'upstox',scope)!=approval_id:
            raise Blocked('approval changed; stop')
        fresh = read_root_json(GATE)
        if validate_gate(fresh,plan_id,approval_id,scope,uid,datetime.now(timezone.utc))!=transition_id:
            raise Blocked('activation changed; stop')
        return approval_id

    # Existing production store and anchor are mandatory. Never let the
    # inherited PilotLedger initialize a missing store or refresh its anchor.
    anchor = Journal.anchor(STORE)
    protected_parent(anchor)
    info = anchor.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode&0o022
            or anchor.read_bytes()!=encoded(plan)):
        raise Blocked('original custodian store registration required')
    pilot = STORE/'pilot.sqlite'
    info = pilot.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid!=uid or info.st_mode&0o077):
        raise Blocked('original private candidate journal required')

    db = ACCOUNT/'usage.sqlite'
    production_snapshot(db)
    budget = ProtectedBudget(ProductionBudget(db,transition_id),WITNESS,check)
    budget.totals()
    results = []
    token = None
    with exclusive(STORE), closing(ProductionLedger(STORE,plan,jobs,approval['permissions'],budget)) as ledger:
        ledger.approval_digest = approval_id
        for job in jobs:
            check()
            existing = ledger.receipt(job)
            if existing:
                # Verify retained bytes before returning cached metadata.
                ledger.raw(existing)
                if existing['status']!='candidate':
                    raise Blocked('previous noncandidate receipt')
                state = 'cached'
            else:
                if token is None:
                    token = hidden_token()
                check()
                state = fetch(ledger,job,token,approval_check=check)
            receipt = ledger.receipt(job)
            if not receipt or receipt['status']!='candidate':
                raise Blocked('candidate not admitted; tranche stopped')
            results.append(dict(job=job.key,transport=state,quality='candidate',
                                research_admission='BLOCKED'))
    return results


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dry-run',action='store_true')
    mode.add_argument('--collect',action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    if args.dry_run:
        plan,jobs = production_plan()
        print(json.dumps(dict(status='NOT_AUTHORIZED_BY_DRY_RUN',
            plan_sha256=digest(encoded(plan)),source_scopes=source_scopes(jobs),
            operations=plan['limits']['operations'],bytes=plan['limits']['bytes'],
            effective_additional_operations=0),indent=2))
    else:
        print(json.dumps(collect(),indent=2))
