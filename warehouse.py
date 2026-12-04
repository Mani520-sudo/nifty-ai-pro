#!/usr/bin/env python3
"""Private directional warehouse. Planning, demo, build and verification are offline."""
import argparse
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sys
import sqlite3
import duckdb
import tempfile

from coverage_pilot import hidden_token
from pilot_budget import Stop, digest, exclusive
from warehouse_fetch import Journal, authorized, fetch, freeze
from warehouse_plan import CAPS, START, latest_completed, registration
from warehouse_store import build, verify

ROOT=Path(__file__).resolve().parent/'data/warehouse-v1'


def demo(root):
    """One explicitly synthetic session with a complete native 1m/5m pair."""
    from datetime import timedelta
    from warehouse_plan import IST
    day=date(2024,4,9)
    with exclusive(root):
        Journal.initialize(root,registration(day,day))
        journal=Journal(root,registration(day,day))
        try:
            for job in journal.allowed.values():
                if job.minutes:
                    start=datetime(2024,4,9,9,15,tzinfo=IST)
                    rows=[[(start+timedelta(minutes=i)).isoformat(),100,101,99,100,0,0]
                          for i in range(0,375,job.minutes)]
                    raw=json.dumps({'status':'success','data':{'candles':rows}}).encode()
                else:
                    raw=(b'Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value\n'
                         b'Nifty 50,09-04-2024,100,101,99,100.20\n')
                journal.store(job,raw,'2024-04-10T00:00:00+00:00')
            folder=build(journal)
            verify(journal,folder)
            build(journal,reconstruct=True)
            print('Synthetic reconstruction verified:',folder.name)
        finally:
            journal.close()


def collect_source(journal, source, approval):
    check = lambda: authorized(approval,journal.id,source)
    check()
    journal.require_source_open(source)
    exhausted=[]
    skipped={}
    token=None
    for job in journal.allowed.values():
        if job.source!=source:
            continue
        if (source=='upstox' and token is None and not journal.receipt(job)
                and journal.job_outcome(job) not in ('exhausted','absent','oversize','slow')):
            token=hidden_token()
        outcome=fetch(journal,job,token,approval_check=check)
        if outcome in ('oversize','slow'):
            skipped[job.key]=outcome
        if outcome=='exhausted':
            exhausted.append(job.key)
    print(json.dumps(dict(exhausted=exhausted,terminal_jobs=skipped,attempts_and_charged_bytes=journal.totals())))


def check_custody_approval(approval):
    evaluator=approval.get('evaluator_uid')
    development=approval.get('development_uid')
    if (type(evaluator) is not int or type(development) is not int or development<0
            or evaluator!=os.geteuid() or evaluator==development):
        raise Stop('registration requires the reviewed evaluator account, distinct from development')


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['plan','demo','register','review','collect','build','verify'])
    parser.add_argument('--through',type=date.fromisoformat)
    parser.add_argument('--approval',type=Path)
    parser.add_argument('--source',choices=['nse','upstox'])
    args=parser.parse_args()
    if args.action=='demo':
        with tempfile.TemporaryDirectory() as tmp:
            demo(Path(tmp)/'warehouse')
        return
    bound=latest_completed(datetime.now(timezone.utc))
    args.through = args.through or bound
    if not START<=args.through<=bound:
        raise Stop('end exceeds completed, reviewed calendar')
    plan=registration(START,args.through)
    fingerprint=digest(freeze(plan))
    if args.action=='plan':
        print(json.dumps(dict(plan_sha256=fingerprint, start=str(START), through=str(args.through),
                              upstox_jobs=sum('api.upstox.com' in u for u in plan['routes']),
                              nse_jobs=sum('archives.nseindia.com' in u for u in plan['routes']),
                              caps=CAPS,split_policy=plan['split_policy']),indent=2))
        return
    Journal.require_private_owner(ROOT)
    if args.action in ('collect','review','register'):
        if not args.approval or not args.source:
            raise Stop('local reviewed approval file and explicit source required')
        approval=json.loads(args.approval.read_bytes())
        authorized(approval,fingerprint,args.source)
    with exclusive(ROOT):
        if args.action=='register':
            check_custody_approval(approval)
            Journal.initialize(ROOT,plan)
            print('Registered local warehouse:',fingerprint)
            return
        journal=Journal(ROOT,plan)
        try:
            if args.action=='collect':
                collect_source(journal,args.source,approval)
            elif args.action=='review':
                journal.review(args.source,approval)
                print('Recorded source recovery review:',args.source)
            else:
                for sealed in (False,True):
                    folder=build(journal,reconstruct=args.action=='verify',sealed=sealed)
                    verify(journal,folder)
                    print('Verified local snapshot:',folder)
        finally:
            journal.close()


if __name__=='__main__':
    try:
        main()
    except Stop as exc:
        sys.exit(str(exc))
    except (OSError,KeyError,ValueError,TypeError,duckdb.Error,sqlite3.Error):
        sys.exit('Warehouse stopped. Check local input, state and permissions.')
