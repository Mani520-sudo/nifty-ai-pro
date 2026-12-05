"""Synthetic candidate interface tests; no real data or estimators."""
import unittest
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd

from research_integration import (BASE_FEATURES, CONTEXT_NUMERIC, ContextSpec,
                                  FeatureSpec, SyntheticLineage, build_candidate_frame)


def fixture(minutes=1,n=8,day=date(2024,4,9),opening='09:15',lookback=2):
    start = pd.Timestamp(f'{day} {opening}',tz='Asia/Kolkata')
    t = pd.date_range(start+pd.Timedelta(minutes,unit='min'),periods=n,
                      freq=f'{minutes}min').tz_convert('UTC')
    c = np.arange(100,100+n,dtype='int64')
    bars = pd.DataFrame(dict(timestamp=t,available_at=t+pd.Timedelta(1,unit='s'),
                             version_id=[f'b{i}' for i in range(n)],
                             open=c,high=c+2,low=c-2,close=c+1))
    decisions = pd.DataFrame(dict(decision_id=[f'd{i}' for i in range(n)],
                                  bar_close=t,cutoff=t+pd.Timedelta(2,unit='s')))
    spec = FeatureSpec(minutes,lookback,day,opening)
    lineage = SyntheticLineage('synthetic:fixture','synthetic:feed','synthetic:index',
                              'index_points','represented_numeric_no_rescale',
                              'synthetic_clock','development','fold-A')
    return bars,decisions,spec,lineage


def build(b,d,s,l,cs=None,ctx=None):
    return build_candidate_frame(b,d,spec=s,lineage=l,context_spec=cs,context=ctx)


class IntegrationTests(unittest.TestCase):
    def test_geometry_levels_and_roles(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            f = build(b,d,s,l)
            self.assertEqual(f.X.columns.tolist(),list(BASE_FEATURES))
            self.assertEqual(f.X.index.tolist(),d.decision_id.tolist())
            self.assertEqual(f.scheduled_count,375//minutes)
            self.assertEqual(f.decisions.bar_state.tolist(),['ready']*8)
            self.assertEqual(f.decisions.levels_state.tolist(),['warmup']*2+['ready']*6)
            self.assertEqual(f.X['geometry__signed_body_fraction'].iat[0],.25)
            self.assertEqual(f.X['levels__prior_support'].iat[2],98)
            self.assertEqual(f.X['levels__prior_resistance'].iat[2],103)
            self.assertEqual(f.X['levels__close_state'].iat[2],'at_resistance')
            self.assertEqual(str(f.X['geometry__zero_range'].dtype),'boolean')
            self.assertEqual(f.decisions.context_state.tolist(),['disabled']*8)
            self.assertTrue(f.decisions.context_version_id.isna().all())
            self.assertFalse(set(f.X)&{'target','future_return','cutoff','version_id'})

    def test_late_current_and_history_recovery(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            b.loc[1,'available_at'] = d.loc[3,'cutoff']
            f = build(b,d,s,l)
            self.assertEqual(f.decisions.bar_state.iloc[:4].tolist(),
                             ['ready','unavailable','ready','ready'])
            self.assertEqual(f.decisions.levels_state.iloc[:4].tolist(),
                             ['warmup','current_unavailable','history_unavailable','ready'])
            self.assertTrue(f.X.iloc[1].isna().all())
            self.assertTrue(pd.isna(f.X['levels__prior_support'].iat[2]))
            self.assertEqual(f.X['levels__prior_support'].iat[3],99)
            self.assertTrue(pd.isna(f.decisions.bar_version_id.iat[1]))
            b.loc[1,'available_at'] += pd.Timedelta(1,unit='ns')
            g = build(b,d,s,l)
            self.assertEqual(g.decisions.levels_state.iat[3],'history_unavailable')
            self.assertEqual(g.decisions.levels_state.iat[4],'ready')

    def test_missing_slot_retained_and_no_compression(self):
        b,d,s,l = fixture()
        f = build(b.drop(index=2),d,s,l)
        self.assertEqual(len(f.X),len(d))
        self.assertEqual(f.decisions.levels_state.tolist(),
                         ['warmup','warmup','current_unavailable','history_unavailable',
                          'history_unavailable','ready','ready','ready'])
        self.assertEqual(f.X['levels__prior_support'].iat[5],101)
        self.assertTrue(f.X.iloc[2].isna().all())

    def test_context_independence_and_provenance(self):
        b,d,s,l = fixture()
        cs = ContextSpec('synthetic:vix','synthetic:external','synthetic_units',120)
        ctx = pd.DataFrame(dict(observation_time=[d.bar_close.iat[0],d.bar_close.iat[2]],
                                available_at=[d.cutoff.iat[1],d.cutoff.iat[2]],
                                version_id=['v0','v2'],value=[-0.0,2.0]))
        f = build(b.drop(index=2),d,s,l,cs,ctx)
        self.assertEqual(f.X.columns.tolist(),list(BASE_FEATURES+CONTEXT_NUMERIC))
        self.assertEqual(f.decisions.context_state.iloc[:6].tolist(),
                         ['not_yet_available','ready','ready','ready','stale','stale'])
        self.assertTrue(np.signbit(f.X['context__value'].iat[1]))
        self.assertEqual(f.X['context__value'].iat[2],2)
        self.assertEqual(f.decisions.bar_state.iat[2],'unavailable')
        self.assertEqual(f.decisions.context_version_id.iat[2],'v2')
        self.assertTrue(pd.isna(f.decisions.context_version_id.iat[4]))
        g = build(b.drop(index=2),d,s,l,cs,ctx.iloc[::-1])
        pd.testing.assert_frame_equal(f.X,g.X)
        pd.testing.assert_frame_equal(f.decisions,g.decisions)

    def test_prefix_future_release_and_original_index(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            d.index = pd.MultiIndex.from_tuples([('x',i%2) for i in range(len(d))])
            oldb,oldd = b.copy(deep=True),d.copy(deep=True)
            f = build(b,d,s,l)
            self.assertTrue(f.original_index.equals(d.index))
            for n in range(len(d)+1):
                p = build(b,d.iloc[:n],s,l)
                pd.testing.assert_frame_equal(f.X.iloc[:n],p.X)
                pd.testing.assert_frame_equal(f.decisions.iloc[:n],p.decisions)
                p = build(b.iloc[:n],d.iloc[:n],s,l)
                pd.testing.assert_frame_equal(f.X.iloc[:n],p.X)
                pd.testing.assert_frame_equal(f.decisions.iloc[:n],p.decisions)
            future = b.copy()
            future.loc[4:,['open','high','low','close']] *= 2
            future.loc[4:,'available_at'] += pd.Timedelta(500,unit='s')
            g = build(future,d,s,l)
            pd.testing.assert_frame_equal(f.X.iloc[:4],g.X.iloc[:4])
            pd.testing.assert_frame_equal(f.decisions.iloc[:4],g.decisions.iloc[:4])
            missing = b.drop(index=1)
            late = b.copy()
            late.loc[1,'available_at'] = d.cutoff.iat[-1]+pd.Timedelta(1,unit='s')
            a,z = build(missing,d,s,l),build(late,d,s,l)
            pd.testing.assert_frame_equal(a.X,z.X)
            pd.testing.assert_frame_equal(a.decisions,z.decisions)
            pd.testing.assert_frame_equal(b,oldb)
            pd.testing.assert_frame_equal(d,oldd)

    def test_flat_and_exact_integer(self):
        b,d,s,l = fixture(n=3,lookback=1)
        k = 2**53
        for col in ('open','high','low','close'):
            b[col] = pd.Series([k,k+1,k+1],dtype='UInt64')
        f = build(b,d,s,l)
        self.assertTrue(f.X['geometry__zero_range'].iat[0])
        self.assertTrue(pd.isna(f.X['geometry__signed_body_fraction'].iat[0]))
        self.assertEqual(f.X['levels__close_state'].iat[1],'above_resistance')
        self.assertEqual(f.X['levels__support_distance'].iat[1],2**-53)
        self.assertEqual(f.X['levels__close_state'].iat[2],'at_both')
        self.assertTrue(pd.isna(f.X['levels__channel_position'].iat[2]))

    def test_registered_windows_and_partition_barriers(self):
        for opening in ('09:15','11:30'):
            b,d,s,l = fixture(day=date(2024,3,2),opening=opening)
            f = build(b,d,s,l)
            self.assertEqual(f.scheduled_count,45 if opening=='09:15' else 60)
            self.assertEqual(f.decisions.levels_state.iat[0],'warmup')
        b,d,s,l = fixture()
        for bad in (replace(s,day=date(2024,4,10)),replace(s,day=date(2025,1,1)),
                    replace(s,day=date(2026,8,4)),replace(s,day=date(2024,4,6)),
                    replace(s,window_open='11:30')):
            with self.assertRaises(ValueError):
                build(b,d,bad,l)
        with self.assertRaises(ValueError):
            build(b,d,s,replace(l,partition='validation'))
        with self.assertRaises(ValueError):
            build(b,d,s,replace(l,source='upstox'))

    def test_scope_declarations_require_scalar_text(self):
        b,d,s,l = fixture(n=4)
        for field in ('partition','normalization','release_basis','window_open'):
            owner = s if field=='window_open' else l
            correct = getattr(owner,field)
            for value in (np.ma.masked,np.array([correct]),pd.NA,None,
                          np.str_(correct),[correct],True,correct+' '):
                for count in (0,len(d)):
                    with self.subTest(field=field,value=repr(value),count=count):
                        bs = replace(s,**{field:value}) if field=='window_open' else s
                        bl = replace(l,**{field:value}) if field!='window_open' else l
                        with self.assertRaises(ValueError):
                            build(b,d.iloc[:count],bs,bl)
        for count in (0,len(d)):
            f = build(b,d.iloc[:count],s,l)
            self.assertEqual(len(f.X),count)
            self.assertEqual(f.spec.window_open,s.window_open)
            self.assertEqual(f.lineage,l)

    def test_independent_output_indexes(self):
        b,d,s,l = fixture(n=4)
        d.index = pd.Index(['a','b','a','b'],name='original')
        for count in (0,len(d)):
            f = build(b,d.iloc[:count],s,l)
            self.assertIsNot(f.X.index,f.decisions.index)
            f.X.index.name = 'changed'
            self.assertEqual(f.decisions.index.name,'decision_id')
            self.assertIn('decision_id',f.decisions.reset_index().columns)
            self.assertEqual(f.original_index.name,'original')
            f = build(b,d.iloc[:count],s,l)
            f.decisions.index.name = 'changed'
            self.assertEqual(f.X.index.name,'decision_id')
            self.assertEqual(d.index.name,'original')

    def test_strict_validation_and_empty(self):
        b,d,s,l = fixture()
        for bad in (b.iloc[::-1],pd.concat([b,b.iloc[-1:]]),
                    b.assign(version_id='x'),b.assign(high=0),
                    b.assign(available_at=b.timestamp-pd.Timedelta(1,unit='ns')),
                    b.assign(timestamp=b.timestamp+pd.Timedelta(1,unit='ns')),
                    b.assign(target=1)):
            with self.assertRaises(ValueError):
                build(bad,d,s,l)
        for bad in (d.iloc[1:],d.drop(index=2),d.assign(decision_id='x'),
                    d.assign(cutoff=d.bar_close-pd.Timedelta(1,unit='ns')),
                    d.assign(cutoff=d.bar_close+pd.Timedelta(1,unit='min')),
                    d.assign(cutoff=d.cutoff.dt.tz_localize(None)),d.assign(target=1)):
            with self.assertRaises(ValueError):
                build(b,bad,s,l)
        with self.assertRaises(ValueError):
            build(b,d,s,l,ContextSpec('synthetic:x','synthetic:y','u',0),None)
        f = build(b.iloc[:0],d.iloc[:0],s,l)
        self.assertEqual(f.X.columns.tolist(),list(BASE_FEATURES))
        self.assertTrue(f.X.empty)
        self.assertEqual(str(f.X['levels__support_touched'].dtype),'boolean')
        g = build(b,d,replace(s,lookback=10**400),l)
        self.assertEqual(g.decisions.levels_state.tolist(),['warmup']*8)
