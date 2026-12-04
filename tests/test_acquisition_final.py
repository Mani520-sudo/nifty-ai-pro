"""Review regressions using synthetic approvals, response bodies and private throwaway stores."""
from datetime import date, datetime, timezone
from io import BytesIO
import json
import sqlite3
import unittest
from zipfile import ZipFile

import duckdb
import test_acquisition as pilot
from acquisition import collect, prepare, review_source
from acquisition_adapters import make_job, normalize, verify_master
from pilot_budget import Stop, digest, encoded
from warehouse_plan import calendar_day
from warehouse_store import grid


class FinalReviewTests(unittest.TestCase):
    setUp = pilot.AcquisitionTests.setUp
    collect = pilot.AcquisitionTests.collect
    jobplan = pilot.AcquisitionTests.jobplan

    def fred(self,*products):
        self.jobplan(*(dict(dataset='fx' if series=='DEXINUS' else 'crude',day=pilot.DAY,
                            instrument=series,vintage='2024-04-15') for series in products))

    def fetch(self):
        return collect(self.root,self.plan,self.jobs,self.doc,opener=self.transport,
                       archive_dir=self.root.parent,sleep=lambda _:None,fred_key_reader=lambda:'fixture-fred')

    def recovery(self,source='fred'):
        now = datetime.now(timezone.utc).isoformat()
        self.doc.update(issued_utc=now,recovery=dict(reviewed_utc=now,source=source,attempt_id=1))
        return lambda:review_source(self.root,self.plan,self.jobs,source,self.doc,self.root.parent)

    def test_retired_gold_news_and_duplicate_logical_archive(self):
        for job in (dict(dataset='gold',instrument='GOLDAMGBD228NLBM',day=pilot.DAY),
                    dict(dataset='historical_news',day=pilot.DAY,archive_sha256='1'*64)):
            with self.assertRaises(ValueError):
                make_job(job)
        rbi = dict(dataset='rbi',day=pilot.DAY,archive_sha256='1'*64)
        with self.assertRaisesRegex(ValueError,'logical job'):
            self.jobplan(rbi,dict(rbi,archive_sha256='2'*64))
        with self.assertRaisesRegex(ValueError,'reuse'):
            self.jobplan(rbi,dict(rbi,day='2024-04-10'))

    def test_route_specific_400_and_404_allow_other_products_and_cache(self):
        self.fred('DEXINUS','DCOILBRENTEU')
        self.transport.open.side_effect = [
            pilot.Response(encoded(dict(error_code=400,error_message='Bad Request.  The series does not exist.')),400),
            pilot.Response(b'',404)]
        for _ in range(2):
            self.assertEqual([r['transport'] for r in self.fetch()],['route_invalid','absent'])
        self.assertEqual(self.transport.open.call_count,2)

    def test_unknown_400_suspends_source(self):
        self.fred('DEXINUS','DCOILBRENTEU')
        self.transport.open.return_value = pilot.Response(b'unknown service-wide error fixture-fred',400)
        for _ in range(2):
            with self.assertRaises(Stop):
                self.fetch()
        self.assertEqual(self.transport.open.call_count,1)
        self.assertNotIn(b'fixture-fred',(self.root/'pilot.sqlite').read_bytes())

    def test_json_401_can_resume_with_new_credential(self):
        self.fred('DEXINUS')
        self.transport.open.side_effect = [pilot.Response(b'',401),pilot.Response(b'',404)]
        with self.assertRaisesRegex(Stop,'401'):
            self.fetch()
        result = collect(self.root,self.plan,self.jobs,self.doc,opener=self.transport,
                         archive_dir=self.root.parent,sleep=lambda _:None,fred_key_reader=lambda:'replacement')
        self.assertEqual(result[0]['transport'],'absent')

    def test_review_denial_is_scoped_durable_and_preserves_usage(self):
        self.fred('DEXINUS')
        old = dict(self.doc)
        self.transport.open.side_effect = [pilot.Response(b'',403),pilot.Response(b'',402)]
        with self.assertRaises(Stop):
            self.fetch()
        review = self.recovery()
        with self.assertRaisesRegex(Stop,'provider reauthorization'):
            review()
        evidence = b'synthetic provider restoration decision'
        sha = digest(evidence)
        (self.root.parent/sha).write_bytes(evidence)
        self.doc['recovery'].update(provider_access_restored=True,provider_evidence_sha256=sha,attempt_id=9)
        with self.assertRaises(Stop):
            review()
        self.doc['recovery']['attempt_id'] = 1
        self.assertEqual(review()['attempt_id'],1)
        with self.assertRaises(Stop):
            review()
        with self.assertRaisesRegex(Stop,'predates'):
            collect(self.root,self.plan,self.jobs,old,opener=self.transport,archive_dir=self.root.parent)
        with self.assertRaises(Stop):
            self.fetch()
        with sqlite3.connect(self.root/'pilot.sqlite') as conn:
            self.assertEqual(conn.execute('select status from attempts order by id').fetchall(),[(403,),(402,)])
            self.assertEqual(conn.execute('select attempt_id from reviews').fetchall(),[(1,)])
        with sqlite3.connect(self.root.parent/'account/usage.sqlite') as conn:
            self.assertEqual(conn.execute('select count(*) from reservations').fetchone(),(2,))
            self.assertEqual(conn.execute('select attempt from holds').fetchall(),[(2,)])
        self.root = self.root.parent/'another'
        self.root.mkdir(mode=0o700)
        self.fred('DCOILBRENTEU')
        with self.assertRaisesRegex(Stop,'suspended'):
            self.fetch()
        self.assertEqual(self.transport.open.call_count,2)

    def test_429_persists_window_and_limits_extreme_delay(self):
        self.fred('DEXINUS')
        self.transport.open.return_value = pilot.Response(b'',429,{'Retry-After':'3600'})
        for _ in range(2):
            with self.assertRaisesRegex(Stop,'retry window'):
                self.fetch()
        self.root = self.root.parent/'another'
        self.root.mkdir(mode=0o700)
        self.fred('DCOILBRENTEU')
        with self.assertRaisesRegex(Stop,'retry window'):
            self.fetch()
        # A separate fixture account exercises malformed windows independently.
        independent = self.root.parent/'independent'
        independent.mkdir(mode=0o700)
        self.root = independent/'pilot'
        self.root.mkdir(mode=0o700)
        self.fred('DCOILBRENTEU')
        self.transport.open.return_value = pilot.Response(b'',429,{'Retry-After':'99999999999'})
        with self.assertRaisesRegex(Stop,'invalid retry window'):
            self.fetch()
        with self.assertRaisesRegex(Stop,'suspended'):
            self.fetch()

    def test_weekly_vintages_and_date_only_calendar(self):
        spec = dict(dataset='macro',instrument='ICSA',day='2024-04-06')
        with self.assertRaises(ValueError):
            make_job(spec)
        with self.assertRaises(ValueError):
            make_job(dict(spec,vintage='2024-04-19',day='2024-04-09'))
        job = make_job(dict(spec,vintage='2024-04-19'))
        def row(start,end,v):
            return dict(date=spec['day'],realtime_start=start,realtime_end=end,value=v)
        rows = [row('2024-04-11','2024-04-17','100'),row('2024-04-18','2024-04-19','110')]
        normalized, = normalize(job,encoded(dict(count=2,offset=0,observations=rows)))
        self.assertEqual(normalized,dict(period=spec['day'],as_of='2024-04-19',vintage='2024-04-18',value='110'))
        self.assertIsNone(job.published_utc)
        rows[1]['realtime_start'] = '2024-04-17'
        with self.assertRaises(ValueError):
            normalize(job,encoded(dict(count=2,offset=0,observations=rows)))
        job = make_job(dict(dataset='event_calendar',day=pilot.DAY,release_id=10))
        row, = normalize(job,encoded(dict(count=1,offset=0,release_dates=[dict(date=pilot.DAY)])))
        self.assertIsNone(row['publication_time'])

    def test_wdi_sealed_update_and_absent_vintage(self):
        job = make_job(dict(dataset='macro',day='2023-12-31',instrument='FP.CPI.TOTL.ZG',
                            captured_utc='2024-10-01T00:00:00Z',archive_sha256='1'*64))
        for updated in ('2024-10-02','2026-01-01'):
            with self.assertRaisesRegex(ValueError,'custody'):
                normalize(job,encoded([dict(lastupdated=updated),[]]))

    def test_upstox_window_grid_and_dated_identity(self):
        spec = dict(pilot.EQUITY,day='2024-04-15',through='2024-04-18')
        job = make_job(spec)
        self.assertTrue(job.url.endswith('/5/2024-04-18/2024-04-15'))
        with self.assertRaisesRegex(ValueError,'overlapping'):
            self.jobplan(spec,dict(pilot.EQUITY,day='2024-04-16'))
        with self.assertRaisesRegex(ValueError,'custody boundary'):
            make_job(dict(pilot.EQUITY,through='2024-04-12'))
        for end in ('2024-04-08','2024-04-11','2024-05-02','2026-01-01'):
            with self.assertRaises(ValueError):
                make_job(dict(spec,through=end))
        master = encoded(dict(spec,universe='NIFTY 50',valid_from=pilot.DAY,valid_through='2024-04-16',
                              source_reference='synthetic',first_known_utc='2024-04-08T00:00:00Z'))
        with self.assertRaises(ValueError):
            verify_master(dict(spec,master_sha256=digest(master)),master)
        candles = []
        for day in (job.day,date(2024,4,16),job.through):
            candles += [[t.isoformat(),10,11,9,10,1,0] for t in sorted(grid(day,calendar_day(day)['windows'],5))]
        def payload(values):
            return encoded(dict(status='success',data=dict(candles=values)))
        self.assertEqual(len(normalize(job,payload(candles))),len(candles))
        for minutes in (1,5):
            self.assertIn(f'/minutes/{minutes}/',make_job(dict(spec,minutes=minutes)).url)
        with self.assertRaises(ValueError):
            make_job(dict(spec,minutes=15))
        for partial in (candles[:-1],candles+[candles[-1]]):
            with self.assertRaises(ValueError):
                normalize(job,payload(partial))

    def test_parquet_receipt_and_restart_integrity(self):
        self.transport.open.return_value = pilot.Response(pilot.CSV)
        self.collect()
        with sqlite3.connect(self.root/'pilot.sqlite') as conn:
            receipt = json.loads(conn.execute('select receipt from records').fetchone()[0])
        path = self.root/receipt['parquet']['path']
        with duckdb.connect(':memory:') as db:
            self.assertEqual(db.execute('select schema_version,raw_sha256,research_admission,first_available_utc from read_parquet(?)',
                                        [str(path)]).fetchone(),(3,digest(pilot.CSV),'BLOCKED',None))
        path.rename(path.with_suffix('.unavailable'))
        with self.assertRaisesRegex(Stop,'Parquet checksum'):
            self.collect()
        self.transport.open.assert_called_once()

    def test_prior_usage_integrity(self):
        self.doc['opening_balance']['earlier_pilots']['bytes'] += 1
        with self.assertRaisesRegex(Stop,'reviewed private summary'):
            self.collect()
        self.transport.open.assert_not_called()

    def test_daily_settlement_preserves_price_unit(self):
        job = make_job(dict(dataset='oi_volume',day=pilot.DAY,format='legacy'))
        buf = BytesIO()
        with ZipFile(buf,'w') as z:
            z.writestr(job.url.rsplit('/',1)[1][:-4],
                       'INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,CONTRACTS,OPEN_INT,TIMESTAMP,OPEN,HIGH,LOW,CLOSE,SETTLE_PR\n'
                       'OPTIDX,NIFTY,25-Apr-2024,22500,CE,12,17,09-Apr-2024,12,14,11,13,12.5\n')
        row, = normalize(job,buf.getvalue())
        self.assertEqual((row['daily_settlement'],row['price_unit']),('12.5','INR premium per unit'))

    def test_month_schedule_and_multi_session_bounded_restart(self):
        schedule = dict(cadence='cash_months',template=dict(dataset='india_vix',minutes=5),
                        through='2024-04-18')
        schedule['from'] = '2024-04-09'
        plan,jobs = prepare(dict(schedules=[schedule]),self.root,account=self.root.parent/'account')
        self.assertEqual([(str(j.day),str(j.through or j.day)) for j in jobs],
                         [('2024-04-09','2024-04-09'),('2024-04-10','2024-04-10'),('2024-04-12','2024-04-18')])
        self.jobplan(plan['manifest']['jobs'][-1])
        candles = []
        for day in (date(2024,4,d) for d in (12,15,16,18)):
            candles.extend([[t.isoformat(),10,11,9,10,None] for t in sorted(grid(day,calendar_day(day)['windows'],5))])
        self.transport.open.return_value = pilot.Response(encoded(dict(status='success',data=dict(candles=candles))))
        self.assertEqual(self.collect()[0]['quality'],'candidate')
        self.assertEqual(self.collect()[0]['transport'],'cached')
        self.transport.open.assert_called_once()
        self.root = self.root.parent/'oversize'
        self.root.mkdir(mode=0o700)
        self.jobplan(plan['manifest']['jobs'][-1])
        self.transport.open.return_value = pilot.Response(b'',headers={'Content-Length':str(3*1024**2+1)})
        with self.assertRaisesRegex(Stop,'excessive response length'):
            self.collect()
        self.assertEqual(self.collect()[0]['transport'],'oversize')

    def test_missing_observation_quarantines_one_fred_product(self):
        self.fred('DEXINUS','DCOILBRENTEU')
        row = dict(date=pilot.DAY,realtime_start=pilot.DAY,realtime_end='2024-04-15',value='42')
        self.transport.open.side_effect = [pilot.Response(encoded(dict(count=0,offset=0,observations=[]))),
                                           pilot.Response(encoded(dict(count=1,offset=0,observations=[row])))]
        self.assertEqual([r['quality'] for r in self.fetch()],['quarantine','candidate'])
        with sqlite3.connect(self.root/'pilot.sqlite') as conn:
            receipt = json.loads(conn.execute('select receipt from records where job=?',(self.jobs[1].key,)).fetchone()[0])
        self.assertIsNone(receipt['vintage_date'])
        self.assertIsNone(receipt['first_available_utc'])
