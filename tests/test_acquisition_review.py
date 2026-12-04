"""Synthetic corrections to PR1. No network clients issue real requests."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from io import BytesIO
import json
import sqlite3
from threading import Barrier, Event, Lock
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from acquisition import collect, prepare
from acquisition_adapters import make_job, normalize
from acquisition_budget import AccountBudget, LIFETIME
from pilot_budget import Stop, digest, encoded
import test_acquisition as pilot


class ReviewTests(unittest.TestCase):
    setUp = pilot.AcquisitionTests.setUp
    jobplan = pilot.AcquisitionTests.jobplan
    collect = pilot.AcquisitionTests.collect

    def test_range_expansion_and_exact_batch_resume(self):
        template = dict(dataset='india_vix')
        schedule = dict(template=template, cadence='cash_sessions', through='2024-04-29')
        schedule['from'] = '2024-04-01'
        plan,jobs = prepare({'schedules':[schedule]},self.root,account=self.root.parent/'account')
        self.assertGreater(len(jobs),8)
        self.assertNotIn(date(2024,4,11),[j.day for j in jobs])
        self.jobplan(*plan['manifest']['jobs'])
        self.assertEqual(self.plan,plan)
        self.doc['approved_batch'] = 1
        with self.assertRaises(Stop):
            collect(self.root,plan,jobs,self.doc,batch=0,opener=self.transport)
        with self.assertRaises(Stop):
            collect(self.root,plan,jobs,self.doc,opener=self.transport)
        self.transport.open.side_effect = [pilot.Response(pilot.CSV.replace(b'09-04-2024',
                                           j.day.strftime('%d-%m-%Y').encode())) for j in jobs[8:16]]
        for state in ('stored','cached'):
            rows = collect(self.root,plan,jobs,self.doc,batch=1,opener=self.transport,archive_dir=self.root.parent,sleep=lambda _:None)
            self.assertEqual([r['job'] for r in rows],[j.key for j in jobs[8:16]])
            self.assertEqual({r['transport'] for r in rows},{state})
        self.assertEqual(self.transport.open.call_count,len(jobs[8:16]))
        self.doc.pop('approved_batch')
        self.doc['campaign_review'] = dict(phase_authorized=True,bulk_scope_approved=True,pilot_review_reference='')
        with self.assertRaises(Stop):
            self.collect()
        self.doc['campaign_review']['pilot_review_reference'] = 'synthetic-only'
        with self.assertRaises(Stop):
            self.collect()
        self.assertEqual(self.transport.open.call_count,len(jobs[8:16]))

    def test_historical_bounds(self):
        for spec in (dict(pilot.VIX,day='2021-12-31'),dict(pilot.VIX,day='2026-01-01'),
                     dict(dataset='crude',instrument='DCOILBRENTEU',day=pilot.DAY,vintage='2026-01-01'),
                     dict(dataset='crude',instrument='DCOILBRENTEU',day=pilot.DAY,vintage='2024-04-08'),
                     dict(dataset='macro',instrument='NY.GDP.MKTP.KD.ZG',day='2024-12-31',
                          published_utc='2026-01-01T00:00:00Z')):
            with self.subTest(spec=spec),self.assertRaises(ValueError):
                make_job(spec)

    def test_same_provider_changed_product_or_route(self):
        previous = self.doc['permissions']['nse']['scope_sha256']
        for spec in (dict(pilot.VIX,day='2024-04-10'),dict(dataset='oi_volume',day=pilot.DAY,format='legacy')):
            self.jobplan(spec)
            self.doc['permissions']['nse']['scope_sha256'] = previous
            with self.assertRaises(Stop):
                self.collect()
        self.transport.open.assert_not_called()

    def test_concurrent_runner_same_store(self):
        entered,release = Event(),Event()
        def opening(*args,**kwargs):
            entered.set()
            if not release.wait(5):
                raise RuntimeError('fixture timeout')
            return pilot.Response(pilot.CSV)
        self.transport.open.side_effect = opening
        with ThreadPoolExecutor(1) as executor:
            first = executor.submit(self.collect)
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaises(Stop):
                    self.collect()
            finally:
                release.set()
            self.assertEqual(first.result()[0]['quality'],'candidate')
        self.assertEqual(self.transport.open.call_count,1)

    def test_plan_byte_budget_and_restart(self):
        self.plan['limits'] = dict(operations=2,bytes=131072)
        self.doc['plan_sha256'] = digest(encoded(self.plan))
        for _ in range(2):
            with self.assertRaisesRegex(Stop,'budget exhausted'):
                self.collect()
        self.transport.open.assert_not_called()

    def test_account_ceiling_across_competing_plans_and_restart(self):
        directory = self.root.parent/'global'
        with closing(AccountBudget(directory)) as account:
            with self.assertRaisesRegex(Stop,'opening balance'):
                account.reserve('unknown',LIFETIME,1)
            account.reconcile(self.doc['opening_balance'],'fixture')
        barrier = Barrier(2)
        registration = Lock()
        def compete(plan):
            with registration:
                handle = AccountBudget(directory)
            with closing(handle):
                barrier.wait(5)
                try:
                    handle.reserve(plan,LIFETIME,100)
                    return True
                except Stop:
                    return False
        with patch.dict(LIFETIME,operations=124,bytes=37192734),ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(compete,('plan-a','plan-b'))),[False,True])
            with closing(AccountBudget(directory)) as budget,self.assertRaises(Stop):
                budget.reserve('new-plan',LIFETIME,51)

    def test_lost_account_checkpoint(self):
        self.transport.open.return_value = pilot.Response(pilot.CSV)
        self.collect()
        (self.root.parent/'account/usage.sqlite').rename(self.root.parent/'backup.sqlite')
        with self.assertRaisesRegex(Stop,'missing account budget'):
            self.collect()
        self.assertEqual(self.transport.open.call_count,1)

    def test_operation_ceiling_counts_interrupted_reads_across_stores(self):
        with patch.dict(LIFETIME,operations=123):
            self.jobplan(pilot.VIX)
            self.transport.open.side_effect = OSError('synthetic interruption')
            with self.assertRaises(Stop):
                self.collect()
            self.root = self.root.parent/'other-plan'
            self.root.mkdir(mode=0o700)
            self.jobplan(dict(pilot.VIX,day='2024-04-10'))
            with self.assertRaisesRegex(Stop,'budget exhausted'):
                self.collect()
            self.assertEqual(self.transport.open.call_count,1)
            with sqlite3.connect(self.root.parent/'account/usage.sqlite') as conn:
                self.assertEqual(conn.execute('select bytes,settled from reservations').fetchall(),
                                 [(128*1024+1,0)])

    def test_quarantine_retention_excludes_unknown_text(self):
        self.doc['permissions']['nse']['retain_quarantine'] = True
        bad = pilot.CSV.replace(b',16,',b',10,')
        self.transport.open.return_value = pilot.Response(bad)
        self.assertEqual(self.collect()[0]['quality'],'quarantine')
        with sqlite3.connect(self.root/'pilot.sqlite') as conn:
            raw,receipt = conn.execute('select body,receipt from records').fetchone()
        self.assertEqual(raw,bad)
        self.assertTrue(json.loads(receipt)['raw_reproducible_from_store'])
        self.root = self.root.parent/'second'
        self.root.mkdir(mode=0o700)
        self.jobplan(pilot.VIX)
        self.doc['permissions']['nse']['retain_quarantine'] = True
        self.transport.open.return_value = pilot.Response(bad.replace(b',10,',b',private-text,'))
        self.collect()
        with sqlite3.connect(self.root/'pilot.sqlite') as conn:
            raw,receipt = conn.execute('select body,receipt from records').fetchone()
        self.assertEqual(raw,b'')
        self.assertFalse(json.loads(receipt)['raw_reproducible_from_store'])

    def test_delayed_and_revised_economic_observation(self):
        first = dict(dataset='macro',day='2024-03-01',instrument='CPIAUCSL',vintage='2024-04-10',
                     published_utc='2024-04-10T13:00:00Z')
        revised = dict(first,vintage='2024-04-19',published_utc='2024-04-19T13:15:00Z')
        for spec in (first,revised):
            evidence = encoded(dict(spec,source_reference='synthetic release metadata'))
            spec['publication_sha256'] = digest(evidence)
            (self.root.parent/digest(evidence)).write_bytes(evidence)
        self.jobplan(first,revised)
        def payload(spec,value):
            return json.dumps(dict(count=1,offset=0,observations=[dict(date=spec['day'],value=value,
                              realtime_start=spec['vintage'],realtime_end=spec['vintage'])])).encode()
        self.transport.open.side_effect = [pilot.Response(payload(first,'81')),pilot.Response(payload(revised,'82'))]
        results = collect(self.root,self.plan,self.jobs,self.doc,opener=self.transport,sleep=lambda _:None,
                          archive_dir=self.root.parent,fred_key_reader=lambda:'fixture-fred-key')
        self.assertEqual([r['quality'] for r in results],['candidate','candidate'])
        with sqlite3.connect(self.root/'pilot.sqlite') as conn:
            receipts = [json.loads(r[0]) for r in conn.execute('select receipt from records')]
        self.assertEqual([r['vintage_date'] for r in receipts],[first['vintage'],revised['vintage']])
        self.assertEqual(receipts[0]['observation_period'],first['day'])
        self.assertEqual(receipts[0]['published_utc'],'2024-04-10T13:00:00+00:00')
        self.assertGreater(receipts[0]['received_utc'],receipts[0]['published_utc'])
        self.assertNotIn(b'fixture-fred-key',(self.root/'pilot.sqlite').read_bytes())
        with self.assertRaises(ValueError):
            normalize(self.jobs[1],payload(first,'81'))

    def test_expired_master_download_and_live_wdi_block(self):
        self.jobplan(dict(dataset='contract_master',day=pilot.DAY,kind='future'))
        with self.assertRaises(ValueError):
            make_job(dict(dataset='macro',day='2024-12-31',instrument='NY.GDP.MKTP.KD.ZG'))
        row = dict(instrument_key='NSE_FO|123|09-04-2024',instrument_type='FUT',exchange='NSE',
                   underlying_key='NSE_INDEX|Nifty 50',expiry=pilot.DAY,lot_size=50,tick_size=0.05)
        self.transport.open.return_value = pilot.Response(json.dumps(dict(status='success',data=[row])).encode())
        self.assertEqual(self.collect()[0]['quality'],'candidate')
        self.assertIn('Authorization',self.transport.open.call_args.args[0].headers)

    def test_json_denial_and_key_echo(self):
        self.jobplan(dict(dataset='contract_master',day=pilot.DAY,kind='future'))
        self.transport.open.return_value = pilot.Response(b'fixture-secret')
        with self.assertRaises(Stop):
            self.collect()
        with self.assertRaises(Stop):
            self.collect()
        self.assertEqual(self.transport.open.call_count,1)
        self.assertNotIn(b'fixture-secret',(self.root/'pilot.sqlite').read_bytes())

    def test_legacy_derivatives_download_and_missing_data(self):
        self.jobplan(dict(dataset='oi_volume',day=pilot.DAY,format='legacy'))
        job, = self.jobs
        def archive(day):
            buf = BytesIO()
            with ZipFile(buf,'w') as z:
                z.writestr(job.url.rsplit('/',1)[1][:-4],
                    'INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,CONTRACTS,OPEN_INT,TIMESTAMP\n'
                    f'OPTIDX,NIFTY,25-Apr-2024,22500,CE,12,17,{day}\n')
            return buf.getvalue()
        self.transport.open.return_value = pilot.Response(archive('09-Apr-2024'))
        self.assertEqual(self.collect()[0]['quality'],'candidate')
        with self.assertRaises(ValueError):
            normalize(job,archive('10-Apr-2024'))
        self.assertNotIn('bid',normalize(job,archive('09-Apr-2024'))[0])

    def test_vix_and_calendar_routes(self):
        job = make_job(dict(pilot.VIX,minutes=1))
        self.assertEqual(job.source,'upstox')
        self.assertIn('NSE_INDEX%7CIndia%20VIX',job.url)
        session = make_job(dict(dataset='sessions',day=pilot.DAY))
        body = json.dumps(dict(status='success',data=[dict(exchange='NSE',start_time=1712634300000,
                                                          end_time=1712656800000)])).encode()
        self.assertEqual(normalize(session,body)[0]['exchange'],'NSE')

    def test_membership_requires_original_dated_snapshot(self):
        spec = dict(dataset='membership',day=pilot.DAY,captured_utc=pilot.DAY+'T06:00:00Z',
                    archive_sha256='b'*64)
        job = make_job(spec)
        body = ('Symbol,Series,ISIN Code\n'+''.join(f'S{i},EQ,INE{i:09d}\n' for i in range(50))).encode()
        self.assertEqual(len(normalize(job,body)),50)
        with self.assertRaises(ValueError):
            make_job(dict(spec,captured_utc='2026-01-01T00:00:00Z'))
        with self.assertRaises(ValueError):
            normalize(job,body.replace(b'INE000000049',b'INE000000001'))

    def test_calendar_date_does_not_create_publication_time(self):
        job = make_job(dict(dataset='event_calendar',day=pilot.DAY,release_id=10))
        row = dict(release_id=10,date=pilot.DAY)
        def body():
            return json.dumps(dict(count=1,offset=0,release_dates=[row])).encode()
        self.assertIsNone(normalize(job,body())[0]['publication_time'])
        row['date'] = '2026-01-01'
        with self.assertRaises(ValueError):
            normalize(job,body())

    def test_udiff_fixed_contract_units_and_zip_member(self):
        job = make_job(dict(dataset='oi_volume',day='2025-04-09',format='udiff'))
        def body(name):
            buf = BytesIO()
            with ZipFile(buf,'w') as z:
                z.writestr(name,'FinInstrmTp,TckrSymb,XpryDt,StrkPric,OptnTp,TtlTradgVol,OpnIntrst,TradDt\n'
                           'IDF,NIFTY,2025-04-24,,,100,200,2025-04-09\n')
            return buf.getvalue()
        row, = normalize(job,body(job.url.rsplit('/',1)[1][:-4]))
        self.assertEqual((row['volume_field'],row['side']),('TtlTradgVol','FUT'))
        with self.assertRaises(ValueError):
            normalize(job,body('wrong.csv'))
