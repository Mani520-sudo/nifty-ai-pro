"""Synthetic dataset contract tests; no model fitting or external data."""
import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal

import numpy as np
import pandas as pd

from research_dataset import (KEY_NAMES,LABEL_KEY_NAMES,build_synthetic_dataset,
    predictor_schema,represented_bars,table_digest)
from research_integration import ContextSpec
from research_multiframe_integration import MultiframeSpec
from research_outcomes import OutcomeSpec
from test_research_integration import fixture
from test_research_shape_integration import PARAMS
from test_research_trend_integration import PERIODS
from test_research_volatility_integration import V
from test_research_regime_integration import R


def run(b,d,s,l,o=None,cs=None,ctx=None,snapshot='synthetic:snapshot',
        representation='represented_numeric'):
    return build_synthetic_dataset(b,d,snapshot_id=snapshot,
        price_representation=representation,spec=s,lineage=l,context_spec=cs,
        context=ctx,shape_spec=PARAMS,trend_spec=PERIODS,volatility_spec=V,
        regime_spec=R,multiframe_spec=MultiframeSpec(1),outcome_spec=o)


class DatasetTests(unittest.TestCase):
    def test_keys_schema_and_ledger(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes,n=8)
            o = OutcomeSpec(5,pd.Timestamp('2024-04-09 10:30',tz='Asia/Kolkata'),
                            pd.Timestamp('2024-04-09 10:31',tz='Asia/Kolkata'))
            f = run(b,d,s,l,o)
            self.assertEqual(f.X.shape,(8,68))
            self.assertEqual(f.X.index.names,list(KEY_NAMES))
            self.assertEqual(f.labels.index.names,list(LABEL_KEY_NAMES))
            self.assertTrue(f.labels.index.droplevel('horizon_minutes').equals(f.X.index))
            self.assertEqual(f.scheduled_count,375//minutes)
            self.assertEqual(dict(f.provenance)['decisions'].local_decision_id.tolist(),
                             d.decision_id.tolist())
            self.assertEqual(f.predictor_schema,predictor_schema(False))
            self.assertEqual(len(f.feature_hashes),6)
            self.assertEqual(dict(f.feature_hashes)['X'],table_digest(f.X))
            self.assertEqual(f.label_hash,table_digest(f.labels))
            self.assertFalse(set(f.X)&set(f.labels))

    def test_namespaces_and_duplicate_detection(self):
        frames = []
        for minutes in (1,5):
            for opening in ('09:15','11:30'):
                b,d,s,l = fixture(minutes,n=4,day=date(2024,3,2),opening=opening)
                f = run(b,d,s,l)
                frames.append(f.X)
        self.assertEqual(len(pd.concat(frames,verify_integrity=True)),16)
        with self.assertRaises(ValueError):
            pd.concat([frames[0],frames[0]],verify_integrity=True)

    def test_labels_later_and_future_inputs(self):
        b,d,s,l = fixture(n=8)
        deadline = pd.Timestamp('2024-04-09 10:30',tz='Asia/Kolkata')
        o = OutcomeSpec(5,deadline,d.cutoff.iat[2])
        early = run(b,d.iloc[:3],s,l,o)
        late = run(b,d.iloc[:3],s,l,replace(o,evaluation_asof=deadline))
        plain = run(b,d.iloc[:3],s,l)
        self.assertEqual(early.feature_hashes,late.feature_hashes)
        self.assertEqual(plain.feature_hashes,late.feature_hashes)
        self.assertNotEqual(early.label_hash,late.label_hash)
        self.assertIsNone(plain.labels)
        self.assertEqual(early.labels.outcome_state.tolist(),['target_not_reached']*3)
        self.assertEqual(late.labels.outcome_state.tolist(),['ready']*3)
        changed = b.copy()
        changed.iloc[3:,3:] *= 2
        self.assertEqual(plain.feature_hashes,run(changed,d.iloc[:3],s,l).feature_hashes)

    def test_context_empty_and_missing(self):
        b,d,s,l = fixture()
        cs = ContextSpec('synthetic:ctx','synthetic:feed','u',120)
        ctx = pd.DataFrame(dict(observation_time=b.timestamp.iloc[:0],
            available_at=b.available_at.iloc[:0],version_id=pd.Series([],dtype='object'),
            value=pd.Series([],dtype='float64')))
        f = run(b.iloc[:0],d,s,l,cs=cs,ctx=ctx)
        self.assertEqual(f.X.shape,(8,71))
        self.assertTrue(f.X.isna().all().all())
        self.assertEqual(f.predictor_schema,predictor_schema(True))
        z = run(b.iloc[:0],d.iloc[:0],s,l,cs=cs,ctx=ctx)
        self.assertEqual(z.X.shape,(0,71))
        self.assertEqual(z.X.index.names,list(KEY_NAMES))
        self.assertEqual(z.scheduled_count,f.scheduled_count)

    def test_decimal_boundary_and_admission(self):
        b,d,s,l = fixture()
        dec = b.copy()
        for name in ('open','high','low','close'):
            dec[name] = [Decimal(int(v))/Decimal(4) for v in b[name]]
        converted = represented_bars(dec,'decimal_exact_float64')
        f = run(dec,d,s,l,representation='decimal_exact_float64')
        self.assertEqual(f.feature_hashes,run(converted,d,s,l).feature_hashes)
        self.assertIsInstance(dec.close.iat[0],Decimal)
        for value in (Decimal('0.1'),Decimal('1E+400'),Decimal('1E-400'),
                      Decimal('NaN'),Decimal(0),Decimal(2**53+1),1.25):
            bad = dec.copy()
            bad.loc[7,'close'] = value
            with self.assertRaises(ValueError):
                run(bad,d.iloc[:0],s,l,representation='decimal_exact_float64')
        with self.assertRaises(ValueError):
            run(b,d,s,l,snapshot='real-snapshot')
        with self.assertRaises(ValueError):
            run(b,d,s,replace(l,release_basis='archive_receipt'))
        bad = b.copy()
        bad.loc[0,'available_at'] = pd.NaT
        with self.assertRaises(ValueError):
            run(bad,d,s,l)

    def test_unicode_fingerprint_domain(self):
        b,d,s,l = fixture(n=3)
        o = OutcomeSpec(1,pd.Timestamp('2024-04-09 10:30',tz='Asia/Kolkata'),
                        pd.Timestamp('2024-04-09 10:31',tz='Asia/Kolkata'))
        scalar = chr(0x1F600)
        pair = chr(0xD83D)+chr(0xDE00)
        f = run(b,d,s,l,o,snapshot='synthetic:'+scalar)
        g = run(b,d,s,l,o,snapshot='synthetic:'+chr(0x1F601))
        self.assertTrue(all(a[1]!=z[1] for a,z in zip(f.feature_hashes,g.feature_hashes)))
        self.assertNotEqual(f.label_hash,g.label_hash)
        with self.assertRaisesRegex(ValueError,'Unicode scalar'):
            run(b,d,s,l,o,snapshot='synthetic:'+pair)
        good = b.copy()
        good.loc[0,'version_id'] = scalar
        run(good,d,s,l,o)
        bad = b.copy()
        bad.loc[0,'version_id'] = pair
        with self.assertRaisesRegex(ValueError,'Unicode scalar'):
            run(bad,d,s,l,o)
        for frame in (pd.DataFrame({'id':[pair]}),
                      pd.DataFrame({'id':[(scalar,pair)]}),
                      pd.DataFrame({pair:[1]}),
                      pd.DataFrame({'v':[1]},index=pd.Index([pair])),
                      pd.DataFrame({'v':[1]},index=pd.Index([1],name=pair))):
            with self.assertRaisesRegex(ValueError,'Unicode scalar'):
                table_digest(frame)
        self.assertNotEqual(table_digest(pd.DataFrame({'v':[scalar]})),
                            table_digest(pd.DataFrame({'v':[chr(0x1F601)]})))

    def test_empty_key_types_and_hash(self):
        for minutes in (1,5):
            b,d,s,l = fixture(minutes)
            o = OutcomeSpec(5,pd.Timestamp('2024-04-09 10:30',tz='Asia/Kolkata'),
                            pd.Timestamp('2024-04-09 10:31',tz='Asia/Kolkata'))
            cs = ContextSpec('synthetic:ctx','synthetic:feed','u',120)
            ctx = pd.DataFrame(dict(observation_time=b.timestamp.iloc[:0],
                available_at=b.available_at.iloc[:0],version_id=pd.Series([],dtype='object'),
                value=pd.Series([],dtype='float64')))
            for c,values in ((None,None),(cs,ctx)):
                for outcome in (None,o):
                    full = run(b,d,s,l,outcome,cs=c,ctx=values)
                    empty = run(b,d.iloc[:0],s,l,outcome,cs=c,ctx=values)
                    a = (('X',full.X),)+full.provenance
                    z = (('X',empty.X),)+empty.provenance
                    if outcome is not None:
                        a += (('labels',full.labels),)
                        z += (('labels',empty.labels),)
                    for (name,x),(_,y) in zip(a,z):
                        expected = x.iloc[:0].copy()
                        expected.index = expected.index.remove_unused_levels()
                        pd.testing.assert_frame_equal(expected,y)
                        self.assertEqual(y.index.names,x.index.names)
                        self.assertEqual([str(v.dtype) for v in y.index.levels],
                                         ['object']*5+['int64']*(y.index.nlevels-5))
                        self.assertEqual(list(y.reset_index().dtypes),
                                         list(x.reset_index().dtypes))
                        self.assertEqual(table_digest(expected),table_digest(y))
                        wrong = y.copy()
                        wrong.index = pd.MultiIndex.from_arrays(
                            [pd.Index([],dtype='object') for _ in y.index.names],
                            names=y.index.names)
                        self.assertNotEqual(table_digest(wrong),table_digest(y))

    def test_hash_sign_order_and_ownership(self):
        b,d,s,l = fixture()
        d.index = pd.MultiIndex.from_tuples([('a',i%2) for i in range(len(d))])
        f = run(b,d,s,l)
        self.assertTrue(f.original_index.equals(d.index))
        x = f.X.copy(deep=True)
        column = x.columns[0]
        x.iloc[0,x.columns.get_loc(column)] = 0.
        y = x.copy(deep=True)
        y.iloc[0,y.columns.get_loc(column)] = -0.
        self.assertNotEqual(table_digest(x),table_digest(y))
        self.assertNotEqual(table_digest(x),table_digest(x.iloc[::-1]))
        self.assertNotEqual(table_digest(x),table_digest(x.iloc[:,::-1]))
        f.X.index.names = ['changed']+list(KEY_NAMES[1:])
        self.assertEqual(dict(f.provenance)['decisions'].index.names,list(KEY_NAMES))
        self.assertEqual(f.original_index.names,d.index.names)
