"""Synthetic scheduled-decision multiframe integration tests."""
import unittest
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd

from multiframe_features import multiframe, OUTPUT
from research_multiframe_integration import (MultiframeSpec,MULTIFRAME_COLUMNS,
    MULTIFRAME_SCHEMA_VERSION,build_multiframe_candidate)
from test_research_integration import fixture
from test_research_shape_integration import PARAMS
from test_research_trend_integration import PERIODS
from test_research_volatility_integration import V
from test_research_regime_integration import R, run as regime_run


def run(b,d,s,l,m=MultiframeSpec(1),cs=None,ctx=None):
    return build_multiframe_candidate(b,d,spec=s,lineage=l,context_spec=cs,
        context=ctx,shape_spec=PARAMS,trend_spec=PERIODS,volatility_spec=V,
        regime_spec=R,multiframe_spec=m)


def matrix(f):
    return f.regime.volatility.trend.candidate.X


class MultiframeIntegrationTests(unittest.TestCase):
    def test_complete_parity_and_roles(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes,n=65//minutes)
            f = run(b,d,s,l)
            p = regime_run(b,d,s,l).volatility.trend.candidate
            x = matrix(f)
            pd.testing.assert_frame_equal(x[list(p.X)],p.X)
            expected = multiframe(b,minutes=minutes,lookback=1,decision_delay_seconds=2)
            for name in OUTPUT:
                if name.endswith('_bar_close'):
                    actual = f.history[name]
                else:
                    actual = x['multiframe__'+name]
                pd.testing.assert_series_equal(actual.reset_index(drop=True),
                    expected[name].reset_index(drop=True),check_names=False)
            self.assertEqual(x.columns.tolist(),list(p.X)+list(MULTIFRAME_COLUMNS))
            self.assertEqual(x['multiframe__agreement_state'].iat[-1],'all_up')
            self.assertEqual(f.regime.volatility.trend.candidate.schema_version,MULTIFRAME_SCHEMA_VERSION)
            self.assertEqual(len(MULTIFRAME_COLUMNS),25)

    def test_missing_current_and_late_bin(self):
        b,d,s,l = fixture(n=12)
        b.loc[2,'available_at'] = d.cutoff.iat[6]
        b = b.drop(index=5)
        f = run(b,d,s,l)
        self.assertEqual(f.history.m5_state.iloc[4:8].tolist(),
                         ['bin_unavailable','bin_unavailable','warmup','warmup'])
        self.assertEqual(f.history.m5_dependency_version_ids.iat[6],
                         ('b0','b1','b2','b3','b4'))
        self.assertEqual(f.history.m1_state.iat[5],'bin_unavailable')
        self.assertTrue(pd.isna(matrix(f)['multiframe__m5_close'].iat[9]))
        b.loc[2,'available_at'] += pd.Timedelta(1,unit='ns')
        self.assertEqual(run(b,d,s,l).history.m5_state.iat[6],'bin_unavailable')
        # A missing current candle after a complete higher bin does not hide it.
        g = run(b.drop(index=7),d,s,l)
        self.assertEqual(g.history.m5_state.iat[7],'warmup')
        self.assertEqual(g.history.m1_state.iat[7],'bin_unavailable')

    def test_split_windows_and_no_finer_axis(self):
        for opening,n in (('09:15',9),('11:30',12)):
            b,d,s,l = fixture(minutes=5,n=n,day=date(2024,3,2),opening=opening)
            f = run(b,d,s,l)
            self.assertTrue((f.history.m1_state=='unsupported').all())
            self.assertTrue(matrix(f).filter(regex='^multiframe__m1_').isna().all().all())
            self.assertTrue((f.history.m30_state.iloc[:5]=='not_due').all())
            self.assertEqual(f.history.m30_state.iat[5],'warmup')
            self.assertEqual(f.history.m30_state.iat[-1],'ready' if n==12 else 'warmup')
            self.assertEqual(len(f.history.m30_dependency_version_ids.iat[-1]),12 if n==12 else 6)

    def test_explicit_variable_cutoffs_and_no_stale_bin(self):
        b,d,s,l = fixture(n=12)
        b.loc[4,'available_at'] = b.timestamp.iat[4]+pd.Timedelta(3,unit='s')
        d.loc[4,'cutoff'] = b.available_at.iat[4]
        f = run(b,d,s,l)
        self.assertEqual(f.history.m5_state.iat[4],'warmup')
        self.assertEqual(f.history.m5_state.iat[9],'ready')
        self.assertEqual(f.history.m5_dependency_version_ids.iat[9],tuple(b.version_id.iloc[:10]))
        d.loc[4,'cutoff'] -= pd.Timedelta(1,unit='ns')
        g = run(b,d,s,l)
        self.assertEqual(g.history.m5_state.iat[4],'bin_unavailable')
        self.assertEqual(g.history.m5_state.iat[5],'warmup')
        h = run(b.drop(index=8),d,s,l)
        self.assertTrue((h.history.m5_state.iloc[9:]=='bin_unavailable').all())

    def test_prefix_empty_and_ownership(self):
        b,d,s,l = fixture(n=12)
        b.index = pd.Index(['x']*len(b))
        d.index = pd.MultiIndex.from_tuples([('d',i%2) for i in range(len(d))])
        f = run(b,d,s,l)
        for n in range(len(d)+1):
            g = run(b.iloc[:n],d.iloc[:n],s,l)
            pd.testing.assert_frame_equal(matrix(f).iloc[:n],matrix(g))
            pd.testing.assert_frame_equal(f.history.iloc[:n],g.history)
        g = run(b.iloc[:0],d,s,l)
        self.assertTrue(matrix(g)[list(MULTIFRAME_COLUMNS)].isna().all().all())
        matrix(f).index.name='changed'
        self.assertEqual(f.history.index.name,'decision_id')
        self.assertEqual(f.regime.history.index.name,'decision_id')

    def test_explicit_api_validation(self):
        b,d,s,l = fixture()
        explicit = d[['bar_close','cutoff']]
        kw = dict(minutes=1,lookback=1,decision_delay_seconds=None)
        a = multiframe(b,decisions=explicit,**kw)
        z = multiframe(b,minutes=1,lookback=1,decision_delay_seconds=2)
        pd.testing.assert_frame_equal(a,z)
        for bad in (explicit.iloc[::-1],explicit.assign(cutoff=explicit.bar_close-pd.Timedelta(1,unit='ns')),
                    explicit.assign(cutoff=explicit.bar_close+pd.Timedelta(1,unit='min')),
                    explicit.assign(cutoff=explicit.cutoff.dt.tz_localize(None)),
                    explicit.drop(columns='cutoff')):
            with self.assertRaises(ValueError):
                multiframe(b,decisions=bad,**kw)
        with self.assertRaises(ValueError):
            multiframe(b,minutes=1,lookback=1,decision_delay_seconds=2,decisions=explicit)
        for bad in (None,MultiframeSpec(True),MultiframeSpec(0),MultiframeSpec(np.int64(2))):
            with self.assertRaises(ValueError):
                run(b,d.iloc[:0],s,l,bad)
