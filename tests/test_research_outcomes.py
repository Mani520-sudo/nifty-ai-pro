"""Synthetic outcome tests; no fitting or real market data."""
import unittest
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd

from research_outcomes import OUTPUT, OutcomeSpec, direction_outcomes
from test_research_integration import fixture, build


def make_spec(b,d,s,horizon=5,deadline='10:30',asof=None):
    limit = pd.Timestamp(f'{s.day} {deadline}',tz='Asia/Kolkata')
    if asof is None:
        asof = max(limit,d.cutoff.max())+pd.Timedelta(1,unit='s') if len(d) else limit
    return OutcomeSpec(horizon,limit,asof)


def run(b,d,s,l,o):
    return direction_outcomes(b,d,spec=s,lineage=l,outcome_spec=o)


class OutcomeTests(unittest.TestCase):
    def test_separate_direction_and_provenance(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes,n=8)
            o = make_spec(b,d,s)
            x = build(b,d,s,l)
            z = run(b,d,s,l,o)
            f = z.labels
            n = 5//minutes
            self.assertEqual(f.columns.tolist(),list(OUTPUT))
            self.assertEqual(f.index.tolist(),x.X.index.tolist())
            self.assertEqual(z.scheduled_count,x.scheduled_count)
            self.assertEqual(f.outcome_state.tolist(),['ready']*(8-n)+['outcome_unavailable']*n)
            self.assertEqual(f.future_return.iat[0],n/101)
            self.assertEqual(f.movement.iat[0],1)
            self.assertEqual(f.target.iat[0],1)
            self.assertEqual(f.target_end.iat[0],b.timestamp.iat[n])
            self.assertEqual(f.outcome_available_at.iat[0],b.available_at.iat[n])
            self.assertEqual(f.dependency_version_ids.iat[0],tuple(b.version_id.iloc[:n+1]))
            self.assertTrue(f.iloc[-1,4:].isna().all())
            self.assertFalse(set(x.X)&set(OUTPUT))
            pd.testing.assert_frame_equal(x.X,build(b,d,s,l).X)

    def test_deadline_and_window(self):
        b,d,s,l = fixture(5,n=15)
        o = make_spec(b,d,s,horizon=5)
        f = run(b,d,s,l,o).labels
        self.assertEqual(f.outcome_state.iloc[-2:].tolist(),['ready','after_deadline'])
        self.assertEqual(f.target_end.iat[-2],o.deadline)
        b,d,s,l = fixture(5,n=9,day=date(2024,3,2))
        o = make_spec(b,d,s,horizon=5,deadline='10:00')
        f = run(b,d,s,l,o).labels
        self.assertEqual(f.outcome_state.iat[-1],'outside_window')
        self.assertEqual(f.target_end.iat[-1],b.timestamp.iat[-1]+pd.Timedelta(5,unit='min'))

    def test_late_origin_and_missing_intermediate(self):
        b,d,s,l = fixture(n=8)
        o = make_spec(b,d,s,horizon=5)
        b.loc[0,'available_at'] = d.cutoff.iat[0]+pd.Timedelta(1,unit='ns')
        f = run(b,d,s,l,o).labels
        self.assertEqual(f.outcome_state.iat[0],'origin_unavailable')
        self.assertTrue(f.iloc[0,4:].isna().all())
        b.loc[0,'available_at'] = d.cutoff.iat[0]
        f = run(b.drop(index=3),d,s,l,o).labels
        self.assertEqual(f.outcome_state.iat[0],'outcome_unavailable')
        self.assertEqual(f.outcome_state.iat[3],'origin_unavailable')

    def test_exact_release_and_evaluation_cutoff(self):
        b,d,s,l = fixture(n=7)
        d = d.iloc[:1]
        t = b.timestamp.iat[5]
        b.loc[3,'available_at'] = t+pd.Timedelta(3,unit='s')
        o = make_spec(b,d,s,asof=t-pd.Timedelta(1,unit='ns'))
        self.assertEqual(run(b,d,s,l,o).labels.outcome_state.iat[0],'target_not_reached')
        o = replace(o,evaluation_asof=b.available_at.iat[3]-pd.Timedelta(1,unit='ns'))
        self.assertEqual(run(b,d,s,l,o).labels.outcome_state.iat[0],'outcome_unavailable')
        o = replace(o,evaluation_asof=b.available_at.iat[3])
        f = run(b,d,s,l,o).labels
        self.assertEqual(f.outcome_state.iat[0],'ready')
        self.assertEqual(f.outcome_available_at.iat[0],b.available_at.iat[3])
        self.assertEqual(f.dependency_version_ids.iat[0],tuple(b.version_id.iloc[:6]))

    def test_exact_movement_not_rounded_prices(self):
        b,d,s,l = fixture(n=4)
        k = 2**53
        for col in ('open','high','low','close'):
            b[col] = pd.Series([k,k+1,k+1,k],dtype='UInt64')
        o = make_spec(b,d,s,horizon=1)
        f = run(b,d,s,l,o).labels
        self.assertEqual(f.movement.iloc[:3].tolist(),[1,0,-1])
        self.assertEqual(f.target.iloc[:3].tolist(),[1,0,0])
        self.assertEqual(f.origin_close.iat[0],f.target_close.iat[0])
        self.assertEqual(f.future_return.iat[0],2**-53)
        self.assertEqual(f.future_return.iat[1],0)

    def test_future_versions_and_feature_independence(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes,n=8)
            n = 5//minutes
            d = d.iloc[:2]
            d.index = pd.MultiIndex.from_tuples([('a',0),('a',0)])
            x = build(b,d,s,l)
            o = make_spec(b,d,s,asof=d.cutoff.iat[-1])
            f = run(b,d,s,l,o)
            before = b.copy(deep=True)
            future = b.copy()
            future.loc[2:,['open','high','low','close']] *= 2
            future.loc[2:,'available_at'] += pd.Timedelta(1000,unit='s')
            pd.testing.assert_frame_equal(f.labels,run(future,d,s,l,o).labels)
            pd.testing.assert_frame_equal(x.X,build(future,d,s,l).X)
            pd.testing.assert_frame_equal(x.decisions,build(future,d,s,l).decisions)
            self.assertTrue(f.original_index.equals(d.index))
            pd.testing.assert_frame_equal(b,before)
            late = replace(o,evaluation_asof=b.available_at.iat[1+n])
            self.assertEqual(run(b,d,s,l,late).labels.outcome_state.tolist(),['ready']*2)

    def test_mixed_resolution_and_nanosecond_provenance(self):
        b,d,s,l = fixture(n=7)
        d = d.iloc[:1]
        b['timestamp'] = b.timestamp.dt.as_unit('s').dt.tz_convert('America/New_York')
        b['available_at'] = b.available_at.dt.as_unit('ns')
        b.loc[5,'available_at'] += pd.Timedelta(1,unit='ns')
        d['bar_close'] = d.bar_close.dt.as_unit('ms').dt.tz_convert('Asia/Kolkata')
        d['cutoff'] = d.cutoff.dt.as_unit('us')
        t = b.available_at.iat[5]
        o = make_spec(b,d,s,asof=t-pd.Timedelta(1,unit='ns'))
        self.assertEqual(run(b,d,s,l,o).labels.outcome_state.iat[0],'outcome_unavailable')
        f = run(b,d,s,l,replace(o,evaluation_asof=t)).labels
        self.assertEqual(f.outcome_available_at.iat[0],t)
        self.assertEqual(str(f.outcome_available_at.dtype),'datetime64[ns, UTC]')

    def test_strict_validation_and_empty(self):
        b,d,s,l = fixture(5)
        o = make_spec(b,d,s)
        for bad in (replace(o,horizon_minutes=True),replace(o,horizon_minutes=1),
                    replace(o,horizon_minutes=2),replace(o,deadline=pd.NaT),
                    replace(o,deadline=pd.Timestamp('2024-04-09 09:00',tz='Asia/Kolkata')),
                    replace(o,evaluation_asof=d.cutoff.iat[0]-pd.Timedelta(1,unit='ns')),
                    replace(o,evaluation_asof=pd.Timestamp('2024-04-09'))):
            with self.assertRaises(ValueError):
                run(b,d,s,l,bad)
        for bad in (b.iloc[::-1],b.assign(version_id='x'),b.assign(high=0),
                    b.assign(available_at=b.timestamp-pd.Timedelta(1,unit='ns')),
                    b.assign(target=1)):
            with self.assertRaises(ValueError):
                run(bad,d,s,l,o)
        for bad in (d.iloc[1:],d.assign(decision_id='x'),d.assign(target=1),
                    d.assign(cutoff=d.bar_close+pd.Timedelta(5,unit='min'))):
            with self.assertRaises(ValueError):
                run(b,bad,s,l,o)
        f = run(b.iloc[:0],d.iloc[:0],s,l,o).labels
        self.assertTrue(f.empty)
        self.assertEqual(f.columns.tolist(),list(OUTPUT))
        self.assertEqual(str(f.target.dtype),'Int8')
        self.assertEqual(str(f.outcome_available_at.dtype),'datetime64[ns, UTC]')
