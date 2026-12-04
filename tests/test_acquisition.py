"""Private pilot regression tests. All bytes and approval decisions are synthetic."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from acquisition import collect, prepare, source_scopes
from acquisition_adapters import DATASETS, SUPPORTED, make_job, normalize, verify_master
from pilot_budget import Stop, digest
from warehouse_plan import calendar_day
from warehouse_store import grid


DAY = '2024-04-09'
VIX = dict(dataset='india_vix', day=DAY)
EQUITY = dict(dataset='constituent', day=DAY, minutes=5, instrument='NSE_EQ|INE000000001',
              master_sha256='a'*64)
CSV = (b'Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value\n'
       b'India VIX,09-04-2024,15,16,13,14\n')


class Response(BytesIO):
    def __init__(self, body, code=200, headers=None):
        super().__init__(body)
        self.code = code
        self.headers = headers or {}
    def getcode(self):
        return self.code


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'pilot'
        self.root.mkdir(mode=0o700)
        self.jobplan(VIX)
        self.transport = Mock()

    def jobplan(self, *specs):
        self.plan, self.jobs = prepare({'jobs':list(specs)}, self.root, account=self.root.parent/'account')
        scopes = source_scopes(self.jobs)
        from pilot_budget import encoded
        instant = datetime.now(timezone.utc)
        balance = dict(all_prior_usage_reviewed=True)
        for name,operations,size in [('warehouse',120,37192461),('earlier_pilots',2,123)]:
            summary = encoded(dict(scope=name,operations=operations,bytes=size,source_evidence_sha256='c'*64))
            (self.root.parent/digest(summary)).write_bytes(summary)
            balance[name] = dict(operations=operations,bytes=size,evidence_sha256=digest(summary))
        self.doc = dict(opening_balance=balance,plan_sha256=digest(encoded(self.plan)), reviewer='fixture', local_only=True,
                        independent_review_approved=True, incremental_inr=0, issued_utc=instant.isoformat(),
                        expires_utc=(instant+timedelta(hours=1)).isoformat(), calendar_and_exceptions_reviewed=True,
                        permissions={j.source:dict(bulk_local_use=True, evidence='synthetic fixture',scope_sha256=scopes[j.source],
                                                   entitlement=True, retention=True, personal_research=True,
                                                   coverage=True, timestamp_semantics=True, rights_id='fixture')
                                     for j in self.jobs})

    def collect(self):
        return collect(self.root, self.plan, self.jobs, self.doc, opener=self.transport,
                       sleep=lambda _: None, token_reader=lambda: 'fixture-secret', archive_dir=self.root.parent)

    def test_inventory_and_plan_bounds(self):
        self.assertEqual(len(set(DATASETS)), 24)
        self.assertTrue(SUPPORTED.issubset(DATASETS))
        for specs in ([], [VIX]*2, [dict(VIX,day='2026-01-01')], [dict(VIX,day='2024-04-11')],
                      [dict(VIX,url='https://example.org')], [dict(VIX,dataset='greeks')]):
            with self.subTest(specs=specs), self.assertRaises(ValueError):
                prepare({'jobs':specs}, self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_approval_gates_precede_requests(self):
        for key in ('retention','personal_research','entitlement','coverage','timestamp_semantics'):
            self.doc['permissions']['nse'][key] = False
            with self.assertRaises(Stop):
                self.collect()
            self.doc['permissions']['nse'][key] = True
        self.doc['incremental_inr'] = 1
        with self.assertRaises(Stop):
            self.collect()
        self.transport.open.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_interruption_resume_and_duplicate_prevention(self):
        self.transport.open.side_effect = [OSError(), Response(CSV)]
        with self.assertRaises(Stop):
            self.collect()
        self.assertEqual(self.collect()[0]['quality'], 'candidate')
        self.assertEqual(self.collect()[0]['transport'], 'cached')
        self.assertEqual(self.transport.open.call_count, 2)
        with sqlite3.connect(self.root/'pilot.sqlite') as conn:
            self.assertEqual(conn.execute('select count(*) from attempts').fetchone(), (2,))
            receipt, rows = conn.execute('select receipt,rows from records').fetchone()
        self.assertEqual(json.loads(receipt)['sha256'], digest(CSV))
        self.assertEqual(json.loads(rows)[0]['ohlc'], ['15','16','13','14'])

    def test_retry_after_is_durable(self):
        self.transport.open.return_value = Response(b'', 429, {'Retry-After':'900'})
        for _ in range(2):
            with self.assertRaisesRegex(Stop, 'retry window'):
                self.collect()
        self.assertEqual(self.transport.open.call_count, 1)

    def test_missing_and_malformed_quarantine(self):
        self.transport.open.return_value = Response(CSV.replace(b'India VIX', b'Other'))
        self.assertEqual(self.collect()[0]['quality'], 'quarantine')
        with sqlite3.connect(self.root/'pilot.sqlite') as conn:
            self.assertEqual(conn.execute('select body,rows from records').fetchone(), (b'',b'[]'))

    def test_credential_echo_suspends_without_persistence(self):
        master = json.dumps(dict(EQUITY, universe='NIFTY 50', valid_from=DAY, valid_through=DAY,
                                 source_reference='synthetic', first_known_utc=DAY+'T00:00:00Z')).encode()
        (self.root.parent/digest(master)).write_bytes(master)
        self.jobplan(dict(EQUITY, master_sha256=digest(master)))
        self.transport.open.return_value = Response(b'fixture-secret')
        with self.assertRaises(Stop):
            self.collect()
        with self.assertRaises(Stop):
            self.collect()
        self.assertNotIn(b'fixture-secret', (self.root/'pilot.sqlite').read_bytes())
        self.assertEqual(self.transport.open.call_count, 1)

    def test_contract_identity_and_candle_times(self):
        spec = dict(EQUITY, dataset='expired_option', instrument='NSE_FO|123|2024-04-25',
                    lot=50, strike='22500', side='PE', expiry='2024-04-25')
        job = make_job(spec)
        self.assertIn('123%7C2024-04-25/5minute',job.url)
        with self.assertRaises(ValueError):
            make_job(dict(spec, expiry='2024-04-26'))
        times = sorted(grid(job.day, calendar_day(job.day)['windows'], 5))
        rows = [[t.isoformat(),10,11,9,10,1,0] for t in times]
        def body(rows):
            return json.dumps({'status':'success','data':{'candles':rows}}).encode()
        result = normalize(job, body(rows))
        self.assertEqual(result[0]['close_utc'], '2024-04-09T03:50:00+00:00')
        for invalid in (rows[:-1], rows+[rows[0]], [[*rows[0][:5],-1,0]] + rows[1:]):
            with self.assertRaises(ValueError):
                normalize(job, body(invalid))

    def test_macro_archives_require_exact_bytes_and_vintage(self):
        data = json.dumps(dict(count=1, offset=0, observations=[dict(date=DAY, realtime_start=DAY,
                               realtime_end=DAY,value='83.1')])).encode()
        self.jobplan(dict(dataset='fx',day=DAY,instrument='DEXINUS',vintage=DAY,archive_sha256=digest(data)))
        file = self.root.parent/digest(data)
        file.write_bytes(b'wrong')
        with self.assertRaises(Stop):
            self.collect()
        file.write_bytes(data)
        self.assertEqual(self.collect()[0]['quality'], 'candidate')
        self.assertEqual(self.collect()[0]['transport'], 'cached')
        self.transport.open.assert_not_called()
        with self.assertRaises(ValueError):
            normalize(self.jobs[0], data.replace(b'2024-04-09', b'2025-04-09'))

    def test_wdi_annual_period_and_identity(self):
        job = make_job(dict(dataset='macro',day='2024-12-31',instrument='FP.CPI.TOTL.ZG',captured_utc='2025-12-31T00:00:00Z',archive_sha256='b'*64))
        row = dict(indicator=dict(id=job.instrument),countryiso3code='IND',date='2024',value=3.15)
        def body():
            return json.dumps([dict(total=1,pages=1,page=1,sourceid='2',lastupdated='2025-06-01'),[row]]).encode()
        self.assertEqual(normalize(job, body())[0]['value'], '3.15')
        row['value'] = None
        with self.assertRaises(ValueError):
            normalize(job, body())

    def test_blocked_source_leaves_other_approved_source_runnable(self):
        self.jobplan(EQUITY, VIX)
        del self.doc['permissions']['upstox']
        self.transport.open.return_value = Response(CSV)
        blocked, ok = self.collect()
        self.assertEqual((blocked['quality'], ok['quality']), ('blocked','candidate'))
        self.assertEqual(self.transport.open.call_count, 1)
        self.assertFalse(self.transport.open.call_args.args[0].headers)

    def test_master_requires_point_in_time_identity(self):
        evidence = dict(EQUITY, source_reference='synthetic', valid_from=DAY, valid_through=DAY,
                        first_known_utc=DAY+'T04:00:00Z', universe='NIFTY 50')
        for changes in ({}, {'first_known_utc':DAY+'T00:00:00Z','instrument':'other'}):
            body = json.dumps(dict(evidence, **changes)).encode()
            with self.assertRaises(ValueError):
                verify_master(dict(EQUITY, master_sha256=digest(body)), body)

    def test_archived_expiry_master(self):
        job = make_job(dict(dataset='contract_master',day=DAY,kind='option',archive_sha256='b'*64))
        row = dict(instrument_key='NSE_FO|123|09-04-2024', instrument_type='CE', expiry=DAY, exchange='NSE',
                   underlying_key='NSE_INDEX|Nifty 50', lot_size=50, tick_size=0.05, strike_price=22000)
        def body(*rows):
            return json.dumps(dict(status='success',data=rows)).encode()
        self.assertEqual(normalize(job,body(row))[0]['strike'], '22000')
        with self.assertRaises(ValueError):
            normalize(job,body(row,row))

    def test_receipt_corruption_never_triggers_refetch(self):
        self.transport.open.return_value = Response(CSV)
        self.collect()
        with sqlite3.connect(self.root/'pilot.sqlite') as conn:
            conn.execute("UPDATE records SET body=X'00'")
        with self.assertRaisesRegex(Stop,'checksum'):
            self.collect()
        self.assertEqual(self.transport.open.call_count,1)

    def test_lost_checkpoint_stops_before_dispatch(self):
        self.transport.open.return_value = Response(CSV)
        self.collect()
        (self.root/'pilot.sqlite').rename(self.root/'backup')
        with self.assertRaisesRegex(Stop,'checkpoint'):
            self.collect()
        self.assertEqual(self.transport.open.call_count,1)

    def test_rbi_metadata_retains_publication_time(self):
        job = make_job(dict(dataset='rbi', day=DAY, archive_sha256='c'*64))
        xml = (b'<rss><channel><item><pubDate>Tue, 09 Apr 2024 10:00:00 +0530</pubDate>'
               b'<title>Synthetic policy notice</title><link>https://rbi.org.in/example</link>'
               b'</item></channel></rss>')
        row, = normalize(job, xml)
        self.assertEqual(row['published_utc'], DAY+'T04:30:00+00:00')
        for body in (b'<!DOCTYPE rss>'+xml, xml.replace(b'rbi.org.in',b'example.org'),
                     xml.replace(b'2024', b'2026')):
            with self.assertRaises(ValueError):
                normalize(job, body)

    def test_daily_institutional_totals(self):
        job = make_job(dict(dataset='institutional_flows',day=DAY,archive_sha256='f'*64))
        rows = [dict(category=c,date='09-Apr-2024',buyValue='12.50',sellValue='11.50',netValue='1')
                for c in ('FII/FPI *','DII **')]
        self.assertEqual(len(normalize(job,json.dumps(rows).encode())), 2)
        rows[0]['netValue'] = '-9'
        with self.assertRaises(ValueError):
            normalize(job,json.dumps(rows).encode())

    def test_ex_date_is_not_an_announcement_time(self):
        job = make_job(dict(dataset='corporate_actions',day=DAY,archive_sha256='a'*64))
        rows = [dict(isin='INE000000001',subject='Synthetic split',exDate='09-Apr-2024')]
        action, = normalize(job,json.dumps(rows).encode())
        self.assertEqual(action['ex_date'], DAY)
        self.assertNotIn('published_utc', action)
