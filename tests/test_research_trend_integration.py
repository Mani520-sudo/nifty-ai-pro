"""Synthetic trend extension tests; no real data or estimators."""
import unittest
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd

from research_trend_integration import (TrendSpec,TREND_COLUMNS,
                                         TREND_SCHEMA_VERSION,build_trend_candidate)
from research_integration import ContextSpec
from trend_features import trend
from test_research_integration import fixture
from test_research_shape_integration import PARAMS, run as shape_run

PERIODS = TrendSpec(2,4,2,3,2,2)


def run(b,d,s,l,p=PERIODS,cs=None,ctx=None):
    return build_trend_candidate(b,d,spec=s,lineage=l,context_spec=cs,
                                 context=ctx,shape_spec=PARAMS,trend_spec=p)


class TrendIntegrationTests(unittest.TestCase):
    def test_complete_parity_and_roles(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            f = run(b,d,s,l)
            base = shape_run(b,d,s,l).candidate
            pd.testing.assert_frame_equal(f.candidate.X[list(base.X)],base.X)
            pd.testing.assert_frame_equal(f.candidate.decisions,base.decisions)
            expected = trend(b,minutes=minutes,**vars(PERIODS))
            np.testing.assert_array_equal(f.candidate.X[list(TREND_COLUMNS)].to_numpy(),
                                          expected.to_numpy())
            self.assertEqual(f.candidate.X.columns.tolist(),list(base.X)+list(TREND_COLUMNS))
            self.assertEqual(f.history.trend_state.tolist(),['warmup']*4+['ready']*4)
            self.assertEqual(f.history.trend_dependency_version_ids.iat[-1],tuple(b.version_id))
            self.assertEqual(f.candidate.schema_version,TREND_SCHEMA_VERSION)
            self.assertEqual(f.trend_spec,PERIODS)
            self.assertFalse(set(f.candidate.X)&set(f.history))

    def test_delayed_history_replay_and_cutoff(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            b.loc[1,'available_at'] = d.cutoff.iat[4]
            f = run(b,d,s,l)
            self.assertEqual(f.history.trend_state.iloc[:5].tolist(),
                             ['warmup','current_unavailable','warmup','warmup','ready'])
            self.assertTrue(f.candidate.X[list(TREND_COLUMNS)].iloc[1].isna().all())
            self.assertEqual(f.history.trend_dependency_version_ids.iat[3],('b2','b3'))
            self.assertEqual(f.history.trend_dependency_version_ids.iat[4],tuple(b.version_id.iloc[:5]))
            self.assertEqual(f.candidate.X['trend__rsi'].iat[4],100)
            b.loc[1,'available_at'] += pd.Timedelta(1,unit='ns')
            g = run(b,d,s,l)
            self.assertEqual(g.history.trend_state.iat[4],'warmup')
            self.assertEqual(g.history.trend_dependency_version_ids.iat[4],('b2','b3','b4'))
            self.assertEqual(g.history.trend_state.iat[5],'ready')

    def test_missing_slots_and_window_barriers(self):
        for opening in ('09:15','11:30'):
            b,d,s,l = fixture(day=date(2024,3,2),opening=opening)
            f = run(b.drop(index=2),d,s,l)
            self.assertEqual(f.history.trend_state.tolist(),
                             ['warmup','warmup','current_unavailable','warmup',
                              'warmup','warmup','warmup','ready'])
            self.assertEqual(f.history.trend_dependency_version_ids.iat[-1],
                             ('b3','b4','b5','b6','b7'))
            self.assertEqual(f.candidate.X['trend__roc'].iat[5],2/104)
            self.assertIsNone(f.history.trend_dependency_version_ids.iat[2])

    def test_prefix_and_future_metadata(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            d.index = pd.MultiIndex.from_tuples([('x',i%2) for i in range(len(d))])
            b.index = pd.Index(['a']*len(b))
            oldb,oldd = b.copy(deep=True),d.copy(deep=True)
            f = run(b,d,s,l)
            for n in range(len(d)+1):
                g = run(b.iloc[:n],d.iloc[:n],s,l)
                pd.testing.assert_frame_equal(f.candidate.X.iloc[:n],g.candidate.X)
                pd.testing.assert_frame_equal(f.candidate.decisions.iloc[:n],g.candidate.decisions)
                pd.testing.assert_frame_equal(f.history.iloc[:n],g.history)
            future = b.copy()
            future.iloc[4:,3:] *= 2
            future.iloc[4:,future.columns.get_loc('available_at')] += pd.Timedelta(1000,unit='s')
            g = run(future,d,s,l)
            pd.testing.assert_frame_equal(f.candidate.X.iloc[:4],g.candidate.X.iloc[:4])
            pd.testing.assert_frame_equal(f.history.iloc[:4],g.history.iloc[:4])
            self.assertTrue(f.candidate.original_index.equals(d.index))
            pd.testing.assert_frame_equal(b,oldb)
            pd.testing.assert_frame_equal(d,oldd)

    def test_parameters_and_close_domain(self):
        b,d,s,l = fixture()
        for bad in (None,replace(PERIODS,fast=True),replace(PERIODS,slow=2),
                    replace(PERIODS,signal=np.int64(2)),replace(PERIODS,rsi_period=0),
                    replace(PERIODS,roc_period=np.array([2]))):
            with self.assertRaises(ValueError):
                run(b,d.iloc[:0],s,l,bad)
        b2 = b.copy()
        for name in ('open','high','low','close'):
            b2[name] = pd.Series([2**53+1]*len(b),dtype='UInt64')
        with self.assertRaises(ValueError):
            run(b2,d.iloc[:0],s,l)
        z = run(b,d,s,l,TrendSpec(10**100,10**101,1,10**100,10**100,10**100))
        self.assertTrue(z.candidate.X[list(TREND_COLUMNS)].isna().all().all())

    def test_late_history_unused_overflow(self):
        periods = TrendSpec(1,2,1,1,1,1)
        expected = [1.,5/6,1/6,1/6,0.,50.,0.,0.]
        for minutes in (1,5):
            for delayed in (0,1):
                with self.subTest(minutes=minutes,delayed=delayed):
                    b,d,s,l = fixture(minutes,n=3,lookback=5)
                    for col in ('open','high','low','close'):
                        b[col] = [np.nextafter(0.,1.),1.,1.]
                    b.loc[delayed,'available_at'] = d.cutoff.iat[2]
                    prefix = run(b,d.iloc[:2],s,l,periods)
                    f = run(b,d,s,l,periods)
                    np.testing.assert_array_equal(
                        f.candidate.X[list(TREND_COLUMNS)].iloc[2].to_numpy(dtype='float64'),expected)
                    self.assertEqual(f.history.trend_state.iat[2],'ready')
                    self.assertEqual(f.history.trend_dependency_version_ids.iat[2],
                                     ('b0','b1','b2'))
                    pd.testing.assert_frame_equal(prefix.candidate.X,f.candidate.X.iloc[:2])
                    pd.testing.assert_frame_equal(prefix.candidate.decisions,f.candidate.decisions.iloc[:2])
                    pd.testing.assert_frame_equal(prefix.history,f.history.iloc[:2])
                    b.loc[delayed,'available_at'] += pd.Timedelta(1,unit='ns')
                    g = run(b,d,s,l,periods)
                    self.assertEqual(g.history.trend_dependency_version_ids.iat[2],
                                     ('b1','b2') if delayed==0 else ('b2',))
                    b.loc[delayed,'available_at'] = b.timestamp.iat[delayed]
                    with self.assertRaises(ValueError):
                        run(b,d,s,l,periods)

    def test_shared_endpoint_mode(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes,n=8)
            kwargs = dict(minutes=minutes,**vars(PERIODS))
            for frame in (b,b.drop(index=3),b.iloc[:0]):
                full = trend(frame,**kwargs)
                end = trend(frame,endpoint_only=True,**kwargs)
                pd.testing.assert_frame_equal(end,full.iloc[-1:])
            with self.assertRaises(ValueError):
                trend(b,endpoint_only=np.bool_(True),**kwargs)
            b,d,s,l = fixture(minutes,n=3,lookback=5)
            for col in ('open','high','low','close'):
                b[col] = [np.nextafter(0.,1.),1.,1.]
            kwargs = dict(minutes=minutes,**vars(TrendSpec(1,2,1,1,1,1)))
            with self.assertRaises(ValueError):
                trend(b,**kwargs)
            with self.assertRaises(ValueError):
                trend(b.iloc[:2],endpoint_only=True,**kwargs)
            self.assertEqual(trend(b,endpoint_only=True,**kwargs).roc.iat[0],0.)

    def test_context_empty_flat_and_isolation(self):
        b,d,s,l = fixture()
        for name in ('open','high','low','close'):
            b[name] = 100
        cs = ContextSpec('synthetic:test','synthetic:feed','u',120)
        ctx = pd.DataFrame(dict(observation_time=[b.timestamp.iat[0]],
                                available_at=[d.cutoff.iat[0]],version_id=['ctx0'],
                                value=[-0.0]))
        f = run(b,d,s,l,cs=cs,ctx=ctx)
        base = shape_run(b,d,s,l,cs=cs,ctx=ctx).candidate
        pd.testing.assert_frame_equal(f.candidate.X[list(base.X)],base.X)
        self.assertTrue(np.signbit(f.candidate.X['context__value'].iat[0]))
        self.assertEqual(f.candidate.X['trend__rsi'].iat[3],50)
        self.assertEqual(f.candidate.X['trend__efficiency_ratio'].iat[2],0)
        self.assertEqual(f.candidate.X['trend__macd'].iat[3],0)
        f.candidate.X.index.name = 'changed'
        self.assertEqual(f.history.index.name,'decision_id')
        self.assertEqual(f.candidate.decisions.index.name,'decision_id')
        z = run(b.iloc[:0],d.iloc[:0],s,l,cs=cs,ctx=ctx.iloc[:0])
        self.assertTrue(z.candidate.X.empty)
        self.assertEqual(z.candidate.X.columns.tolist(),f.candidate.X.columns.tolist())
        self.assertEqual(str(z.history.trend_state.dtype),'string')
        self.assertEqual(str(z.history.trend_dependency_version_ids.dtype),'object')
