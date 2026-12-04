"""Offline warehouse acceptance tests; every market payload and credential is synthetic."""
from datetime import date, datetime, timedelta, timezone
from io import BytesIO, StringIO
import json
from pathlib import Path
import os
import ssl
import tempfile
import unittest
from unittest.mock import Mock, patch
from contextlib import redirect_stdout

import duckdb

from pilot_budget import Stop, digest, encoded
from pilot_sessions import DEVELOPMENT_DATES
from warehouse import check_custody_approval, collect_source
from warehouse_fetch import Journal, authorized, fetch, read_body
from warehouse_plan import CAPS, CAS_START, IST, Job, calendar_day, jobs, latest_completed, registration, split
from warehouse_store import build, decode_daily, decode_month, grid, verify

DAY=date(2024,4,9)
STAMP='2026-12-03T12:00:00+00:00'


def fixtures(job):
    if job.minutes:
        windows=calendar_day(job.start)['windows']
        rows=[[t.isoformat(),100,102,98,101,0,None] for t in sorted(grid(job.start,windows,job.minutes),reverse=True)]
        return json.dumps({'status':'success','data':{'candles':rows}}).encode()
    return ('Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value\n'
            f'Nifty 50,{job.start:%d-%m-%Y},100,102,98,101.40\n').encode()


class Body(BytesIO):
    def __init__(self, raw, code=200, headers=None):
        super().__init__(raw)
        self.code=code
        self.headers=headers or {}

    def getcode(self):
        return self.code


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'warehouse'

    def journal(self,start=DAY,end=DAY):
        plan=registration(start,end)
        if not self.root.exists():
            self.root.mkdir(mode=0o700)
            Journal.initialize(self.root,plan)
        j=Journal(self.root,plan)
        self.addCleanup(j.close)
        return j

    def populate(self,j,mutator=None):
        for job in j.allowed.values():
            raw=fixtures(job)
            if mutator:
                raw=mutator(job,raw)
            if raw is not None:
                j.store(job,raw,STAMP)

    def approval(self,j):
        if not hasattr(self, 'issued'):
            self.issued = datetime.now(timezone.utc) - timedelta(seconds=1)
        return dict(plan_sha256=j.id,independent_review_approved=True,incremental_inr=0,
                    calendar_and_exceptions_reviewed=True,local_only=True,reviewer='synthetic reviewer',
                    permissions={s:{'bulk_local_use':True,'evidence':'fixture'} for s in ('upstox','nse')},
                    issued_utc=self.issued.isoformat(), expires_utc=(self.issued+timedelta(days=1)).isoformat())

    def run_source(self,j,opener):
        out=StringIO()
        def offline_fetch(*args,**kwargs):
            return fetch(*args,**kwargs,opener=opener,sleep=lambda _:None)
        with patch('warehouse.fetch',side_effect=offline_fetch), patch('warehouse.hidden_token',return_value='private-fixture'), redirect_stdout(out):
            collect_source(j,'upstox',self.approval(j))
        return json.loads(out.getvalue())

    def test_credential_stop_then_resume_other_jobs_with_original_charges(self):
        j=self.journal()
        one,five,_=j.allowed.values()
        opener=Mock()
        opener.open.side_effect=[Body(b'',401),Body(fixtures(one)),Body(fixtures(five))]
        with self.assertRaisesRegex(Stop,'401'):
            self.run_source(j,opener)
        self.assertEqual(opener.open.call_count,1)
        result=self.run_source(self.journal(),opener)
        self.assertEqual(result['exhausted'],[])
        self.assertEqual(j.totals(),(3,len(fixtures(one))+len(fixtures(five))))

    def test_suspensions_require_fresh_source_specific_review_and_keep_attempts(self):
        for code in (402,403,302,200):
            with self.subTest(code=code):
                root=self.root.parent/str(code)
                root.mkdir(mode=0o700)
                plan=registration(DAY,DAY)
                Journal.initialize(root,plan)
                j=Journal(root,plan)
                one,five,ref=j.allowed.values()
                opener=Mock()
                opener.open.side_effect=[Body(b'bad response',code),Body(fixtures(ref)),Body(fixtures(one)),Body(fixtures(five))]
                with self.assertRaises(Stop):
                    self.run_source(j,opener)
                j.close()
                j=Journal(root,plan)
                with self.assertRaisesRegex(Stop,'suspended by attempt 1'):
                    fetch(j,five,'private-fixture',opener=opener)
                self.assertEqual(opener.open.call_count,1)
                fetch(j,ref,opener=opener,sleep=lambda _:None)
                charged=j.totals()
                approval=self.approval(j)
                record=dict(source='upstox',attempt_id=1,reviewed_utc=datetime.now(timezone.utc).isoformat())
                sent,used_approval=j.conn.execute('SELECT sent,approval_sha256 FROM attempts WHERE id=1').fetchone()
                self.assertEqual(used_approval,digest(encoded(approval)))
                before_failure=datetime.fromtimestamp(sent,timezone.utc).isoformat()
                for bad in ({},dict(record,attempt_id=2),dict(record,source='nse'),dict(record,reviewed_utc=before_failure)):
                    with self.assertRaises(Stop):
                        j.review('upstox',dict(approval,recovery=bad))
                good=dict(approval,recovery=record)
                j.review('upstox',good)
                with self.assertRaises(Stop):
                    j.review('upstox',good)
                self.assertEqual(j.conn.execute('SELECT attempt_id,approval_sha256 FROM reviews').fetchone(),(1,digest(encoded(good))))
                self.assertEqual(j.totals(),charged)
                j.close()
                j=Journal(root,plan)
                self.addCleanup(j.close)
                self.run_source(j,opener)
                self.assertEqual(j.totals(),(4,charged[1]+len(fixtures(one))+len(fixtures(five))))

    def test_exhausted_retry_skipped_in_run_restart_and_snapshot(self):
        j=self.journal()
        one,five,_=j.allowed.values()
        opener=Mock()
        opener.open.side_effect=[Body(b'x',503) for _ in range(3)]+[Body(fixtures(five))]
        self.assertEqual(self.run_source(j,opener)['exhausted'],[one.key])
        self.assertEqual(self.run_source(self.journal(),opener)['exhausted'],[one.key])
        self.assertEqual(opener.open.call_count,4)
        self.assertEqual(j.totals(),(4,3+len(fixtures(five))))
        outcomes=json.loads((build(j)/'manifest.json').read_bytes())['identity']['outcomes']
        self.assertEqual((outcomes[one.key],outcomes[five.key]),('exhausted','stored'))

    def test_interrupted_job_at_cap_skipped_without_refunding_reservations(self):
        j=self.journal()
        one,five,_=j.allowed.values()
        for _ in range(CAPS['per_job_attempts']):
            j.reserve(one,lambda _:None)
        opener=Mock()
        opener.open.return_value=Body(fixtures(five))
        result=self.run_source(self.journal(),opener)
        self.assertEqual(result['exhausted'],[one.key])
        self.assertEqual(opener.open.call_count,1)
        self.assertEqual(j.totals(),(4,3*CAPS['candle_response_bytes']+len(fixtures(five))))

    def test_review_at_job_cap_releases_source_without_extra_attempt(self):
        j=self.journal()
        one,five,_=j.allowed.values()
        opener=Mock()
        opener.open.side_effect=[Body(b'x',503),Body(b'x',503),Body(b'',403),Body(fixtures(five))]
        with self.assertRaisesRegex(Stop,'403'):
            self.run_source(j,opener)
        record=dict(source='upstox',attempt_id=3,reviewed_utc=datetime.now(timezone.utc).isoformat())
        j.review('upstox',dict(self.approval(j),recovery=record))
        result=self.run_source(self.journal(),opener)
        self.assertEqual(result['exhausted'],[one.key])
        self.assertEqual(j.totals(),(4,2+len(fixtures(five))))

    def test_missing_control_pair_before_first_raw_cannot_renew_budget(self):
        j=self.journal()
        job=next(iter(j.allowed.values()))
        j.reserve(job,lambda _:None)
        j.close()
        for name in ('registration.json','requests.sqlite'):
            (j.sealed/name).unlink()
        plan=registration(DAY,DAY)
        with self.assertRaisesRegex(Stop,'control state'):
            Journal(self.root,plan)
        with self.assertRaisesRegex(Stop,'already used'):
            Journal.initialize(self.root,plan)
        j.sealed.rmdir()
        with self.assertRaisesRegex(Stop,'registration already consumed'):
            Journal.initialize(self.root,plan)
        self.assertFalse((j.sealed/'requests.sqlite').exists())

    def test_month_boundaries_calendar_and_holdout(self):
        plan=list(jobs(date(2024,2,1),date(2024,3,2)))
        broker=[j for j in plan if j.minutes]
        self.assertEqual([(j.start.day,j.end.day,j.minutes) for j in broker],[(1,29,1),(1,29,5),(1,2,1),(1,2,5)])
        self.assertIn('/2024-02-29/2024-02-01',broker[0].url)
        self.assertFalse(calendar_day(date(2026,1,15))['windows'])
        self.assertTrue(calendar_day(date(2026,2,1))['windows'])
        self.assertEqual(len(grid(date(2024,3,2),calendar_day(date(2024,3,2))['windows'],5)),21)
        self.assertEqual(latest_completed(datetime(2024,3,2,10,5,tzinfo=IST)),date(2024,3,1))
        self.assertEqual(latest_completed(datetime(2024,3,2,12,30,tzinfo=IST)),date(2024,3,1))
        self.assertEqual(latest_completed(datetime(2024,3,3,0,0,tzinfo=IST)),date(2024,3,2))
        self.assertEqual(split(date(2026,2,2)),'sealed')
        self.assertEqual(split(date(2025,2,1)),'validation')
        self.assertTrue(all(split(d)=='development_probe' for d in DEVELOPMENT_DATES))

    def test_wrong_scope_or_credentials_refused_before_dispatch(self):
        j=self.journal()
        mock=Mock()
        for job,token in [(Job('upstox',DAY,DAY,15),'fixture'),(Job('nse',DAY,DAY,0),'fixture'),
                          (Job('upstox',DAY,DAY,1),'injected\nvalue'),(Job('fake',DAY,DAY,1),'fixture')]:
            with self.assertRaises(Stop):
                fetch(j,job,token,opener=mock)
        self.assertEqual(j.totals(),(0,0))
        mock.open.assert_not_called()

    def test_approval_binds_source_expiry_rights_zero_cost_and_digest(self):
        issued = datetime.now(timezone.utc) - timedelta(seconds=1)
        approval=dict(plan_sha256='abc',independent_review_approved=True,incremental_inr=0,
                      calendar_and_exceptions_reviewed=True,local_only=True,reviewer='fixture',
                      permissions={'upstox':{'bulk_local_use':True,'evidence':'fixture'}},
                      issued_utc=issued.isoformat(), expires_utc=(issued+timedelta(days=30)).isoformat())
        authorized(approval,'abc','upstox')
        for doc,sha,source in [(approval,'xyz','upstox'),(approval,'abc','nse'),
                               (dict(approval,incremental_inr=1),'abc','upstox'),
                               (dict(approval,expires_utc=(issued+timedelta(days=30,seconds=1)).isoformat()),'abc','upstox'),
                               (dict(approval,issued_utc=(issued+timedelta(days=1)).isoformat()),'abc','upstox'),
                               (dict(approval,expires_utc='2021-01-01T00:00:00Z'),'abc','upstox')]:
            with self.assertRaises(Stop):
                authorized(doc,sha,source)

    def test_shared_retry_accounting_and_idempotent_resume(self):
        j=self.journal()
        one,five,ref=list(j.allowed.values())
        transport=Mock()
        transport.open.side_effect=[Body(b'err',503),Body(fixtures(one)),Body(fixtures(ref))]
        fetch(j,one,'synthetic-private',opener=transport,sleep=lambda _:None)
        fetch(j,ref,opener=transport,sleep=lambda _:None)
        first=j.totals()
        restarted=self.journal()
        self.assertEqual(fetch(restarted,one,'synthetic-private',opener=transport),'cached')
        self.assertEqual(first,(3,3+len(fixtures(one))+len(fixtures(ref))))
        self.assertEqual(restarted.totals(),first)
        a,b,c=[call.args[0] for call in transport.open.call_args_list]
        self.assertIsNot(a,b)
        self.assertEqual(a.get_method(),'GET')
        self.assertIsNone(a.data)
        self.assertEqual(a.get_header('User-agent'),'NIFTY-AI-PRO/1.1')
        self.assertFalse(c.has_header('Authorization'))
        with patch.dict(CAPS,attempts=3), self.assertRaises(Stop):
            fetch(j,five,'synthetic-private',opener=transport)
        self.assertNotIn(b'synthetic-private',b''.join(p.read_bytes() for p in self.root.rglob('*') if p.is_file()))

    def test_streaming_caps_denials_and_unrecognized_payload(self):
        with self.assertRaises(Stop):
            read_body(Body(b'123456'),5)
        with self.assertRaises(Stop):
            read_body(Body(b'1',headers={'Content-Length':'2'}),5)
        j=self.journal()
        job=next(iter(j.allowed.values()))
        opener=Mock()
        opener.open.return_value=Body(b'synthetic',403)
        for _ in range(2):
            with self.assertRaises(Stop):
                fetch(j,job,'synthetic-private',opener=opener)
        self.assertEqual(opener.open.call_count,1)
        self.assertFalse((j.sealed/'raw').exists())
        other=list(j.allowed.values())[1]
        opener.open.return_value=Body(b'{"status":"error"}')
        with self.assertRaises(Stop):
            fetch(j,other,'synthetic-private',opener=opener,sleep=lambda _:None)
        self.assertFalse((j.sealed/'receipts').exists())

    def test_interrupted_attempt_charges_unknown_bytes_and_resumes_within_caps(self):
        with patch.dict(CAPS,response_bytes=100,candle_response_bytes=60):
            j=self.journal()
            job=next(iter(j.allowed.values()))
            j.reserve(job,lambda _:None)
            reopened=self.journal()
            self.assertEqual(reopened.totals(),(1,60))
            ident,remaining,_=reopened.reserve(job,lambda _:None)
            self.assertEqual(remaining,40)
            with self.assertRaises(Stop):
                reopened.reserve(job,lambda _:None)

    def test_404_is_unavailable_and_never_refetched(self):
        j=self.journal()
        job=next(iter(j.allowed.values()))
        mock=Mock()
        mock.open.return_value=Body(b'missing',404)
        self.assertEqual(fetch(j,job,'fixture',opener=mock),'absent')
        self.assertEqual(fetch(j,job,'fixture',opener=mock),'absent')
        self.assertEqual(mock.open.call_count,1)

    def test_deterministic_parquet_catalog_asof_and_separate_reference(self):
        j=self.journal()
        self.populate(j)
        folder=build(j)
        verify(j,folder)
        self.assertEqual(build(j,reconstruct=True),folder)
        with duckdb.connect(str(folder/'catalog.duckdb'),read_only=True) as db:
            self.assertEqual(db.sql('select count(*) from development_bars').fetchone(),(450,))
            self.assertEqual(db.sql("select count(*) from development_asof(TIMESTAMPTZ '2024-04-09 11:00:00Z')").fetchone(),(0,))
            self.assertEqual(db.sql("select count(*) from development_asof(TIMESTAMPTZ '2026-12-04 00:00:00Z')").fetchone(),(450,))
            self.assertEqual(db.sql('select source from daily_reference').fetchone(),('nse',))
            self.assertEqual(db.sql('select distinct source from bars').fetchone(),('upstox',))
            self.assertEqual(db.sql('select flags,rollup_differences,cast(last_minus_daily_close as double) from quality').fetchone(),
                             ('',0,-0.4))
        p=next(folder.glob('bars/development/accepted/*.parquet'))
        p.chmod(0o600)
        p.write_bytes(b'damaged')
        with self.assertRaisesRegex(Stop,'Parquet'):
            verify(j,folder)

    def test_missing_native_interval_unsubstituted_and_prior_quarantine(self):
        day=date(2022,1,3)
        j=self.journal(day,day)
        self.populate(j,lambda job,raw: None if job.minutes==5 else raw)
        with duckdb.connect(str(build(j)/'catalog.duckdb'),read_only=True) as db:
            flags,missing=db.sql('select flags,missing_5m from quality').fetchone()
            self.assertIn('prior_ohl_disagreement',flags)
            self.assertEqual(missing,75)
            self.assertEqual(db.sql('select count(*) from accepted_bars').fetchone(),(0,))
            self.assertEqual(db.sql('select distinct minutes from bars').fetchall(),[(1,)])

    def test_closing_auction_quarantine_even_on_perfect_grids(self):
        day=date(2026,12,2)
        j=self.journal(day,day)
        self.populate(j)
        with duckdb.connect(str(build(j)/'catalog.duckdb'),read_only=True) as db:
            self.assertEqual(db.sql('select flags,split from quality').fetchone(),
                             ('unresolved_CAS_index_series','development_probe'))
            self.assertEqual(db.sql('select count(*) from accepted_bars').fetchone(),(0,))

    def test_mismatched_daily_and_native_are_quarantined(self):
        j=self.journal()
        def change(job,raw):
            if job.minutes==5:
                p=json.loads(raw)
                p['data']['candles'][0][2]=103
                return json.dumps(p).encode()
            return raw.replace(b',100,102,98,101.40',b',100,104,98,101.40') if not job.minutes else raw
        self.populate(j,change)
        with duckdb.connect(str(build(j)/'catalog.duckdb'),read_only=True) as db:
            result=db.sql('select flags,rollup_differences,delta_high from quality').fetchone()
            self.assertEqual(result,('daily_ohl_disagreement,native_rollup_disagreement',1,-2))

    def test_numeric_identity_timezone_duplicate_and_schema(self):
        job=Job('upstox',DAY,DAY,1)
        row=json.loads(fixtures(job))['data']['candles'][0]
        def payload(rows,**fields):
            return json.dumps({'status':'success','data':dict(candles=rows,**fields)}).encode()
        for index,value in [(1,True),(2,20),(3,-2),(4,'100'),(1,0.00000001)]:
            bad=row.copy()
            bad[index]=value
            _,issues=decode_month(payload([bad]),job)
            self.assertIn('invalid_candle',issues[DAY])
        _,issues=decode_month(payload([row,row]),job)
        self.assertIn('duplicate',issues[DAY])
        for raw in [payload([row],instrument_key='NSE_INDEX|Other'),payload([['2024-04-10T09:15:00+05:30',*row[1:]]]),
                    payload([[row[0][:19],*row[1:]]])]:
            with self.assertRaises(ValueError):
                decode_month(raw,job)
        ref=Job('nse',DAY,DAY,0)
        with self.assertRaises(ValueError):
            decode_daily(fixtures(ref).replace(b'Nifty 50',b'Other'),ref)

    def test_lost_ledger_raw_or_receipt_fails_closed(self):
        j=self.journal()
        job=next(iter(j.allowed.values()))
        r=j.store(job,fixtures(job),STAMP)
        path=j.sealed/'raw'/'development'/job.source/r['sha256']
        path.chmod(0o600)
        path.write_bytes(b'damaged')
        with self.assertRaisesRegex(Stop,'integrity'):
            build(j)
        receipt=j.sealed/'receipts'/'development'/(job.key+'.json')
        receipt.unlink()
        with self.assertRaisesRegex(Stop,'receipt'):
            j.receipt(job)
        (j.sealed/'requests.sqlite').unlink()
        with self.assertRaisesRegex(Stop,'control'):
            self.journal()

    def test_no_training_release_from_missing_or_out_of_session_data(self):
        j=self.journal(DAY,date(2024,4,11))
        one=next(iter(j.allowed.values()))
        rows=json.loads(fixtures(one))
        rows['data']['candles'].insert(0,['2024-04-11T09:15:00+05:30',100,101,99,100,0,0])
        j.store(one,json.dumps(rows).encode(),STAMP)
        with duckdb.connect(str(build(j)/'catalog.duckdb'),read_only=True) as db:
            q=db.sql('select session,flags,missing_1m from quality order by session').fetchall()
            self.assertEqual(q[1][2],375)
            self.assertIn('unexpected_1m',q[2][1])
            self.assertEqual(db.sql('select count(*) from accepted_bars').fetchone(),(0,))

    def test_valid_sealed_rows_excluded_and_nullable_source_fields_preserved(self):
        day=date(2026,1,7)
        j=self.journal(day,day)
        self.populate(j)
        with duckdb.connect(str(build(j)/'catalog.duckdb'),read_only=True) as db:
            self.assertEqual(db.sql('select count(*) from quality').fetchone(),(0,))
            self.assertEqual(db.sql('select count(*) from bars').fetchone(),(0,))
        with duckdb.connect(str(build(j,sealed=True)/'catalog.duckdb'),read_only=True) as db:
            self.assertEqual(db.sql('select flags,split from quality').fetchone(),('','sealed'))
            self.assertEqual(db.sql('select count(*) from bars where raw_oi is null and raw_volume=0').fetchone(),(450,))
            self.assertEqual(db.sql('select count(*) from accepted_bars').fetchone(),(0,))

    def test_physical_isolation_with_mixed_probe_month_and_both_source_modes(self):
        start,end=date(2025,12,29),date(2026,1,7)
        j=self.journal(start,end)
        expected_dates={start+timedelta(days=i) for i in range((end-start).days+1)
                        if calendar_day(start+timedelta(days=i))['windows']}
        for job in j.allowed.values():
            if job.minutes:
                rows=[]
                for day in sorted(expected_dates,reverse=True):
                    if job.start<=day<=job.end:
                        payload=json.loads(fixtures(Job('upstox',day,day,job.minutes)))
                        rows.extend(payload['data']['candles'])
                receipt=j.store(job,json.dumps({'status':'success','data':{'candles':rows}}).encode(),STAMP)
                partition='sealed' if job.start.year==2026 else 'validation'
                self.assertTrue((j.sealed/'raw'/partition/job.source/receipt['sha256']).is_file())
        for references in (False,True):
            if references:
                for job in j.allowed.values():
                    if not job.minutes:
                        j.store(job,fixtures(job),STAMP)
            tier='accepted' if references else 'unverified'
            for sealed in (False,True):
                folder=build(j,sealed=sealed)
                self.assertEqual(folder.parent.parent,j.sealed if sealed else self.root)
                verify(j,folder)
                self.assertEqual(build(j,sealed=sealed,reconstruct=True),folder)
                dates={day for day in expected_dates if (split(day)=='sealed')==sealed}
                with duckdb.connect(str(folder/'catalog.duckdb'),read_only=True) as db:
                    for table in ('bars','quality','daily_reference'):
                        expected=dates if references or table!='daily_reference' else set()
                        self.assertEqual({d for d, in db.sql(f'SELECT DISTINCT session FROM {table}').fetchall()},expected)
                        for day in expected:
                            path=folder/table/split(day)/tier/f'{day:%Y-%m}.parquet'
                            self.assertTrue(path.is_file(),path)
                    self.assertEqual(db.sql('SELECT DISTINCT quality_status FROM quality').fetchall(),[(tier,)])
                    if not sealed:
                        for view in ('validation_bars','accepted_bars','validation_unverified_bars'):
                            self.assertEqual(db.sql(f"SELECT count(*) FROM {view} WHERE session=DATE '2025-12-31'").fetchone(),(0,))
                        n=db.sql('SELECT count(*) FROM validation_unverified_bars').fetchone()[0]
                        self.assertEqual(n,0 if references else 450)
                        n=db.sql('SELECT count(*) FROM accepted_bars').fetchone()[0]
                        self.assertEqual(n,450 if references else 0)
                        self.assertEqual(db.sql("SELECT count(raw_sha256) FROM bars WHERE session=DATE '2026-01-06'").fetchone(),(0,))
                        identity=json.loads((folder/'manifest.json').read_bytes())['identity']
                        self.assertEqual(len(identity['probe_commitments']),2)
                        for job in j.allowed.values():
                            if job.start.year==2026 and (job.minutes or split(job.start)=='sealed'):
                                self.assertNotIn(job.key,identity['receipts'])
                                self.assertNotIn(job.key,identity['outcomes'])
                        self.assertNotIn('2026-01-07',(folder/'manifest.json').read_text())
        private_inodes={p.stat().st_ino for p in j.sealed.rglob('*') if p.is_file()}
        with duckdb.connect() as db:
            for path in self.root.rglob('*'):
                if path.is_relative_to(j.sealed) or not path.is_file():
                    continue
                self.assertNotIn(path.stat().st_ino,private_inodes,path)
                if path.suffix=='.parquet' or path.parent.name=='parquet-objects':
                    days=db.execute('SELECT DISTINCT session FROM read_parquet(?)',[str(path)]).fetchall()
                    self.assertTrue(all(split(d)!='sealed' for d, in days),path)
                else:
                    self.assertIn(path.name,('manifest.json','catalog.duckdb'),path)

    def test_unverified_views_and_permanent_quarantines_without_references(self):
        for day,tier in ((DAY,'unverified'),(date(2022,1,3),'quarantine'),(date(2026,8,4),'quarantine')):
            with self.subTest(day=day):
                self.root=self.root.parent/str(day)
                j=self.journal(day,day)
                self.populate(j,lambda job,raw: raw if job.minutes else None)
                folder=build(j,sealed=split(day)=='sealed')
                self.assertTrue((folder/'bars'/split(day)/tier/f'{day:%Y-%m}.parquet').is_file())
                with duckdb.connect(str(folder/'catalog.duckdb'),read_only=True) as db:
                    self.assertEqual(db.sql('SELECT count(*) FROM accepted_bars').fetchone(),(0,))
                    count=db.sql(f'SELECT count(*) FROM {split(day)}_unverified_bars').fetchone()
                    self.assertEqual(count,(450 if tier=='unverified' else 0,))

    def test_failed_reference_keeps_defective_session_in_quarantine(self):
        j=self.journal()
        self.populate(j,lambda job,raw: raw if job.minutes else raw.replace(b'Nifty 50',b'Other'))
        with duckdb.connect(str(build(j)/'catalog.duckdb'),read_only=True) as db:
            self.assertEqual(db.sql('SELECT quality_status,flags FROM quality').fetchone(),
                             ('quarantine','invalid_nse_response,missing_daily_reference'))

    def test_custody_requires_private_directories_and_distinct_reviewed_accounts(self):
        j=self.journal()
        uid=os.geteuid()
        check_custody_approval(dict(evaluator_uid=uid,development_uid=uid+1))
        for pair in ({},dict(evaluator_uid=uid,development_uid=uid),dict(evaluator_uid=uid+1,development_uid=uid)):
            with self.assertRaises(Stop):
                check_custody_approval(pair)
        for path in (self.root,j.sealed):
            self.assertEqual(path.stat().st_mode & 0o777,0o700)
            path.chmod(0o750)
            with self.assertRaisesRegex(Stop,'0700'):
                self.journal()
            path.chmod(0o700)
        with patch('warehouse_fetch.os.geteuid',return_value=uid+1), self.assertRaisesRegex(Stop,'owner'):
            self.journal()

    def test_stream_redaction_tls_and_private_cache_independence(self):
        from urllib.request import HTTPSHandler, ProxyHandler
        from acquire import NoRedirect
        j=self.journal()
        job=next(iter(j.allowed.values()))
        opener=Mock()
        opener.open.return_value=Body(b'{"status":"success","token":"synthetic-private"}')
        with patch('warehouse_fetch.build_opener',return_value=opener) as factory, self.assertRaisesRegex(Stop,'unsafe'):
            fetch(j,job,'synthetic-private')
        handlers=factory.call_args.args
        self.assertTrue(any(isinstance(h,NoRedirect) for h in handlers))
        self.assertTrue(any(isinstance(h,ProxyHandler) and not h.proxies for h in handlers))
        https=next(h for h in handlers if isinstance(h,HTTPSHandler))
        self.assertTrue(https._context.check_hostname)
        self.assertEqual(https._context.verify_mode,ssl.CERT_REQUIRED)
        self.assertFalse((j.sealed/'raw').exists())
        self.assertFalse((self.root/'preregistration.json').exists())

    def test_daily_reference_release_cannot_leak_into_earlier_feature_availability(self):
        j=self.journal()
        for job in j.allowed.values():
            j.store(job,fixtures(job),'2024-04-11T00:00:00Z' if not job.minutes else '2024-04-10T00:00:00Z')
        with duckdb.connect(str(build(j)/'catalog.duckdb'),read_only=True) as db:
            self.assertEqual(db.sql("select count(*) from development_asof(TIMESTAMPTZ '2024-04-10 10:00:00Z')").fetchone(),(0,))
            self.assertEqual(db.sql("select count(*) from development_asof(TIMESTAMPTZ '2024-04-11 00:00:00Z')").fetchone(),(450,))

    def test_decimals_survive_catalog_and_parquet_without_rounding(self):
        j=self.journal()
        def precision(job,raw):
            if not job.minutes:
                return raw
            payload=json.loads(raw)
            payload['data']['candles'][0][3]=97.123456
            return json.dumps(payload).encode()
        self.populate(j,precision)
        folder=build(j)
        with duckdb.connect(str(folder/'catalog.duckdb'),read_only=True) as db:
            path=next(folder.glob('bars/development/quarantine/*.parquet'))
            low=db.execute('select min(low) from read_parquet(?)',[str(path)]).fetchone()[0]
            self.assertEqual(str(low),'97.123456')
            self.assertEqual(db.sql('select delta_low from quality').fetchone()[0],low-98)

    def test_html_access_page_stops_nse_source_without_caching(self):
        j=self.journal()
        ref=list(j.allowed.values())[-1]
        opener=Mock()
        opener.open.return_value=Body(b'<html>Access page</html>')
        with self.assertRaisesRegex(Stop,'NSE response'):
            fetch(j,ref,opener=opener)
        self.assertIsNone(j.receipt(ref))
        with self.assertRaisesRegex(Stop,'suspended by attempt'):
            fetch(j,ref,opener=opener)
        self.assertEqual(opener.open.call_count,1)

    def test_reference_plan_counts_before_quality_or_embargo(self):
        from collections import Counter
        from warehouse_plan import START, REVIEWED_THROUGH
        plan = list(jobs(START, REVIEWED_THROUGH))
        sessions = [j.start for j in plan if j.source == 'nse']
        self.assertEqual(Counter(d.year for d in sessions),
                         {2022:248, 2023:246, 2024:249, 2025:249, 2026:228})
        self.assertEqual(Counter(split(d) for d in sessions),
                         dict(development=741, validation=248, development_probe=5, sealed=226))
        self.assertEqual(sum(d >= CAS_START for d in sessions), 85)
        self.assertEqual(Counter(j.minutes for j in plan), {1:60, 5:60, 0:1220})
        for m, total in ((1,455395), (5,91079)):
            self.assertEqual(sum(len(grid(d,calendar_day(d)['windows'],m)) for d in sessions), total)

    def test_real_http_response_and_redirect_through_production_opener(self):
        def attach(connection, wire):
            sock = Mock()
            sock.makefile.return_value = BytesIO(wire)
            connection.sock = sock
            return lambda: sock.sendall.call_args.args[0]
        self.check_wire_responses(attach)

    def test_tcp_loopback_chunked_and_redirect(self):
        import socket
        try:
            listener = socket.create_server(('127.0.0.1', 0))
        except PermissionError:
            self.skipTest('sandbox prohibits TCP loopback listener')
        self.addCleanup(listener.close)
        listener.settimeout(2)
        def attach(connection, wire):
            connection.sock = socket.create_connection(listener.getsockname(), timeout=2)
            peer, _ = listener.accept()
            self.addCleanup(peer.close)
            peer.settimeout(2)
            peer.sendall(wire)
            return lambda: peer.recv(4096)
        self.check_wire_responses(attach)

    def check_wire_responses(self, attach):
        # Substitute only the connection below the production opener and HTTP parser.
        from http.client import HTTPSConnection
        j = self.journal()
        one, _, ref = j.allowed.values()
        raw = fixtures(ref)
        responses = [b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n'
                     + f'{len(raw):x}\r\n'.encode() + raw + b'\r\n0\r\n\r\n',
                     b'HTTP/1.1 302 Found\r\nLocation: https://example.invalid/\r\nContent-Length: 0\r\n\r\n']
        peers = []
        def connect(connection):
            peers.append(attach(connection, responses[len(peers)]))
        with patch.object(HTTPSConnection, 'connect', connect):
            self.assertEqual(fetch(j, ref), 'stored')
            with self.assertRaisesRegex(Stop, '302'):
                fetch(j, one, 'synthetic-private', sleep=lambda _:None)
            with self.assertRaisesRegex(Stop, 'suspended'):
                fetch(j, one, 'synthetic-private')
        self.assertEqual(len(peers), 2)
        self.assertTrue(peers[0]().startswith(b'GET /content/indices/'))
        self.assertEqual(j.totals(), (2,len(raw)))
        self.assertEqual(j.raw(j.receipt(ref)), raw)

    def test_exact_limit_probe_and_global_cap(self):
        for headers in ({}, {'Content-Length':'5'}):
            self.assertEqual(read_body(Body(b'12345',headers=headers),5), b'12345')
        for cap, state, charged in ((5,'exhausted',5), (6,'oversize',6)):
            with self.subTest(cap=cap), patch.dict(CAPS, candle_response_bytes=5, response_bytes=cap):
                self.root = self.root.parent/str(cap)
                j = self.journal()
                one = next(iter(j.allowed.values()))
                opener = Mock()
                opener.open.return_value = Body(b'1234567')
                with self.assertRaises(Stop):
                    fetch(j,one,'synthetic-private',opener=opener)
                self.assertEqual(fetch(self.journal(),one,'synthetic-private',opener=opener),state)
                self.assertEqual(j.totals(), (1,charged))
                self.assertEqual(opener.open.call_count,1)

    def test_handled_transport_failures_charge_only_observed_body(self):
        from urllib.error import URLError
        from http.client import IncompleteRead
        j = self.journal()
        one = next(iter(j.allowed.values()))
        opener = Mock()
        partial = Body(b'')
        partial.read1 = Mock(side_effect=[b'12', IncompleteRead(b'3')])
        opener.open.side_effect = [URLError('offline fixture'), partial, Body(fixtures(one))]
        for size, charged in ((0,1),(3,2)):
            with self.assertRaisesRegex(Stop,'interrupted|truncated'):
                fetch(j,one,'synthetic-private',opener=opener,sleep=lambda _:None)
            self.assertEqual(j.totals(),(charged,size))
            self.assertEqual(j.job_outcome(one),'interrupted')
        self.assertEqual(fetch(self.journal(),one,'synthetic-private',opener=opener,sleep=lambda _:None),'stored')
        self.assertEqual(j.totals(),(3,3+len(fixtures(one))))

    def test_slow_and_declared_oversize_jobs_do_not_retry_on_resume(self):
        for state in ('slow','oversize'):
            self.root = self.root.parent/state
            j = self.journal()
            one,five,_ = j.allowed.values()
            body = Body(b'123',headers={'Content-Length':str(CAPS['candle_response_bytes']+1)})
            if state == 'slow':
                body = Body(b'123')
                body.read1 = Mock(side_effect=[b'12',TimeoutError()])
            opener = Mock()
            opener.open.side_effect = [body, Body(fixtures(five))]
            with self.assertRaises(Stop):
                self.run_source(j,opener)
            self.assertEqual(j.job_outcome(one),state)
            result = self.run_source(self.journal(),opener)
            self.assertEqual(result['terminal_jobs'],{one.key:state})
            self.assertEqual(j.job_outcome(five),'stored')
            self.assertEqual(j.totals(),(2,len(fixtures(five))+(2 if state=='slow' else 0)))

    def test_retry_after_huge_or_deferred_is_persistent(self):
        for retry, state in (('9'*5000,'invalid'),('900','retry')):
            self.root = self.root.parent/state
            j = self.journal()
            one = next(iter(j.allowed.values()))
            opener = Mock()
            opener.open.return_value = Body(b'x',429,{'Retry-After':retry})
            with self.assertRaisesRegex(Stop,'retry window'):
                fetch(j,one,'synthetic-private',opener=opener)
            self.assertEqual(j.job_outcome(one),state)
            with self.assertRaises(Stop):
                fetch(self.journal(),one,'synthetic-private',opener=opener)
            self.assertEqual(j.totals(),(1,1))
            self.assertEqual(opener.open.call_count,1)

    def test_snapshot_publication_interruption_before_and_after_rename(self):
        import warehouse_store
        j = self.journal()
        self.populate(j)
        synced = []
        sync_path = warehouse_store.sync_path
        def track(path):
            synced.append(Path(path))
            sync_path(path)
        with patch('warehouse_store.sync_path',side_effect=track), patch('warehouse_store.os.rename',side_effect=OSError):
            with self.assertRaises(OSError):
                build(j)
        self.assertEqual(list((self.root/'snapshots').iterdir()),[])
        self.assertIn('catalog.duckdb',[p.name for p in synced])
        self.assertIn('snapshot',[p.name for p in synced])
        def crash_after_rename(path):
            if path == self.root/'snapshots':
                raise OSError('power loss simulation')
            sync_path(path)
        with patch('warehouse_store.sync_path',side_effect=crash_after_rename), self.assertRaisesRegex(OSError,'simulation'):
            build(j)
        restarted = self.journal()
        published, = (self.root/'snapshots').iterdir()
        self.assertEqual(build(restarted,reconstruct=True),published)
        verify(restarted,published)
