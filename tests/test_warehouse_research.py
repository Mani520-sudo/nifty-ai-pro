"""Research boundary checks using generated warehouse snapshots and synthetic CSVs."""
from contextlib import redirect_stdout
from datetime import date, timedelta
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

import research
from pilot_sessions import DEVELOPMENT_DATES
from test_warehouse import STAMP, fixtures
from warehouse_fetch import Journal
from warehouse_plan import EMBARGO, IST, Job, registration
from warehouse_research import export
from warehouse_store import build



# Synthetic fixtures only: use the frozen registered calendar, not generic weekdays.
def _duo_regular_fixture_dates(start, count):
    from warehouse_plan import calendar_day, REGULAR, REVIEWED_THROUGH
    days = [d for d in pd.date_range(start, REVIEWED_THROUGH)
            if calendar_day(d.date())['windows'] == REGULAR][:count]
    if len(days) != count:
        raise AssertionError('insufficient registered regular fixture sessions')
    return pd.DatetimeIndex(days)

class WarehouseResearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.csv = self.base/'bars.csv'

    def snapshot(self, start, end, *, missing_refs=(), sealed=False):
        root = self.base/'evaluator'
        root.mkdir(mode=0o700)
        plan = registration(start,end)
        Journal.initialize(root,plan)
        journal = Journal(root,plan)
        self.addCleanup(journal.close)
        for job in journal.allowed.values():
            if job.minutes:
                candles = []
                day = job.end
                while day >= job.start:
                    native = Job(job.source,day,day,job.minutes)
                    candles.extend(json.loads(fixtures(native))['data']['candles'])
                    day -= timedelta(days=1)
                body = json.dumps({'status':'success','data':{'candles':candles}}).encode()
            else:
                if job.start in missing_refs:
                    continue
                body = fixtures(job)
            journal.store(job,body,STAMP)
        return build(journal,sealed=sealed)

    def test_fixed_splits_close_labels_embargo_and_cli_without_fitting(self):
        first, last = date(2024,12,31), date(2025,1,3)
        snapshot = self.snapshot(first,last,missing_refs={last})
        self.assertEqual(EMBARGO,{date(2025,1,1),date(2025,12,31)})
        for m in (1,5):
            csv = self.base/f'{m}.csv'
            n = export(snapshot,csv,m)
            self.assertEqual(n,2*375//m)
            frame = research.load(csv,minutes=m)
            self.assertEqual(frame.timestamp.iloc[0],pd.Timestamp(f'{first} 09:15',tz=IST)+pd.Timedelta(m,unit='min'))
            self.assertEqual(frame.timestamp.iloc[-1],pd.Timestamp('2025-01-02 15:30',tz=IST))
            self.assertTrue(frame.snapshot_sha256.eq(snapshot.name).all())
            for part in (frame,research.features(frame,10//m)):
                train,val,held = research.splits(part)
                self.assertEqual(set(train.session),{first})
                self.assertEqual(set(val.session),{date(2025,1,2)})
                self.assertTrue(held.empty)
            self.assertEqual(csv.stat().st_mode & 0o777,0o600)
            with self.assertRaises(FileExistsError):
                export(snapshot,csv,m)
        self.assertEqual(export(snapshot,self.csv,5,include_unverified=True),225)
        with self.assertRaisesRegex(ValueError,'quality'):
            research.load(self.csv)
        with patch.object(sys,'argv',['research.py',str(self.csv),'--allow-unverified','--out',str(self.base/'out')]), \
                patch.object(research,'model_list',side_effect=AssertionError('training path entered')), redirect_stdout(StringIO()):
            research.main()
        folder, = (self.base/'out').iterdir()
        info = json.loads((folder/'direction_report.json').read_text())
        self.assertEqual(info['status'],'warehouse_partitions_prepared')
        self.assertEqual(info['quality_counts_by_session'],{'accepted':2,'unverified':1})
        self.assertEqual(set(info['splits']),{'development','validation'})
        self.assertEqual(info['splits']['validation']['sessions'],2)
        self.assertFalse((folder/'heldout_predictions.csv').exists())

    def test_sealed_catalog_and_damaged_released_catalog_fail_before_export(self):
        day = date(2026,1,7)
        sealed = self.snapshot(day,day,sealed=True)
        with self.assertRaisesRegex(ValueError,'development snapshot'):
            export(sealed,self.csv,5)
        self.assertFalse(self.csv.exists())
        other = self.base/'other'
        other.mkdir()
        self.base = other
        day = date(2024,4,9)
        released = self.snapshot(day,day)
        with (released/'catalog.duckdb').open('ab') as f:
            f.write(b'synthetic corruption')
        with self.assertRaisesRegex(ValueError,'checksum'):
            export(released,self.csv,1)
        self.assertFalse(self.csv.exists())

    def test_export_skips_actual_probe_and_handles_segmented_session(self):
        day = date(2024,3,2)
        self.assertEqual(export(self.snapshot(day,day),self.csv,5),21)
        frame = research.load(self.csv)
        self.assertIn(pd.Timestamp(f'{day} 11:35',tz=IST),set(frame.timestamp))
        self.assertNotIn(pd.Timestamp(f'{day} 10:05',tz=IST),set(frame.timestamp))
        other = self.base/'mixed'
        other.mkdir()
        self.base = other
        csv = other/'probe.csv'
        snap = self.snapshot(date(2024,4,9),date(2024,4,10))
        self.assertEqual(export(snap,csv,1),375)
        self.assertEqual(set(research.load(csv,minutes=1).session),{date(2024,4,9)})

    def test_relabelled_sealed_probe_closed_invalid_and_embargoed_sessions(self):
        day = date(2024,4,9)
        export(self.snapshot(day,day),self.csv,5)
        frame = research.load(self.csv)
        for invalid in {*DEVELOPMENT_DATES, *EMBARGO, date(2026,1,7), date(2024,4,11),
                        date(2024,4,13), date(2021,12,31), date(2027,1,1)}:
            with self.subTest(day=invalid):
                bad = frame.copy()
                bad['session'] = invalid
                bad['timestamp'] += pd.Timedelta((invalid-day).days,unit='D')
                bad['split'] = 'development'
                bad['received_utc'] = bad['inputs_received_utc'] = '2028-01-01T00:00:00Z'
                bad.to_csv(self.csv,index=False)
                with self.assertRaises(ValueError):
                    research.load(self.csv)
                with self.assertRaises(ValueError):
                    research.splits(bad)
        for column,value in [('quality_status','quarantine'),('split','sealed'),('split','validation'),
                             ('split',None),('minutes',1),('rights_id','unknown'),
                             ('session','2024-04-10'),('session','2024-02-30'),
                             ('snapshot_sha256','bad'),('received_utc','2020-01-01T00:00:00Z')]:
            with self.subTest(column=column,value=value):
                bad = frame.copy()
                bad.loc[bad.index[0],column] = value
                bad.to_csv(self.csv,index=False)
                with self.assertRaises(ValueError):
                    research.load(self.csv)
        for bad in (frame.drop(columns='split'),frame.iloc[1:],frame.iloc[::-1]):
            bad.to_csv(self.csv,index=False)
            with self.assertRaises(ValueError):
                research.load(self.csv)

    def test_scheduled_evening_with_zero_morning_feature_rows(self):
        day = date(2024,11,1)
        self.assertEqual(export(self.snapshot(day,day), self.csv, 5),12)
        frame = research.load(self.csv)
        info,predictions = research.run(frame)
        self.assertTrue(predictions.empty)
        self.assertEqual(info['splits']['development'],dict(sessions=0,rows=0))
        self.assertEqual(info['quality_counts_by_session'],dict(accepted=1))

    def test_legacy_session_embargo_has_a_whole_observation_between_each_pair(self):
        days = _duo_regular_fixture_dates('2023-01-01',80).date
        frame = pd.DataFrame({'session':days})
        train,val,held = research.splits(frame)
        for left,right in ((train,val),(val,held)):
            gap = [d for d in days if left.session.max() < d < right.session.min()]
            self.assertEqual(len(gap),1)
