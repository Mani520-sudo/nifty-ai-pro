"""Synthetic nested fold and training eligibility tests."""
import unittest
from dataclasses import replace
from datetime import date, timedelta, timezone

import numpy as np
import pandas as pd

from research_evaluation import (SessionSpan,FoldSpec,OuterFold,EvaluationSpec,
    plan_evaluation,training_eligibility)
from research_outcomes import OutcomeSpec
from test_research_integration import fixture
from test_research_dataset import run
from research_dataset import table_digest


def day(text):
    return date.fromisoformat('2024-'+text)


def span(a,b):
    return SessionSpan(day(a),day(b))


def fold(end,a,b):
    return FoldSpec(span('01-02',end),span(a,b))


def config():
    inner = (fold('01-04','01-08','01-09'),
             fold('01-09','01-11','01-12'),
             fold('01-12','01-16','01-17'))
    outer = (OuterFold(fold('01-19','01-23','01-24'),inner),
             OuterFold(fold('01-24','01-29','01-30'),inner),
             OuterFold(fold('01-30','02-01','02-02'),inner))
    return EvaluationSpec(outer,span('02-06','02-08'),1)


class EvaluationTests(unittest.TestCase):
    def test_nested_calendar(self):
        p = plan_evaluation(config())
        self.assertEqual(len(p.outer),3)
        self.assertTrue(all(len(v)==3 for v in p.inner))
        self.assertEqual(p.outer[0].embargo_days,(day('01-20'),))
        self.assertEqual(p.calibration_embargo_days,(day('02-05'),))
        self.assertEqual(p.outer[0].first_test_open_ns,
            pd.Timestamp('2024-01-23 09:15',tz='Asia/Kolkata').value)
        for outer,inner in zip(p.outer,p.inner):
            for sub in inner:
                self.assertTrue(set(sub.train_days+sub.test_days)<=set(outer.train_days))

    def test_bad_plans(self):
        c = config()
        for v in (replace(c,embargo_sessions=0),replace(c,embargo_sessions=True),
                  replace(c,outer=c.outer[:2]),replace(c,outer=tuple(reversed(c.outer))),
                  replace(c,calibration=span('02-02','02-08')),
                  replace(c,calibration=SessionSpan(date(2025,2,3),date(2025,2,4))),
                  replace(c,outer=(replace(c.outer[0],inner=c.outer[0].inner[:2]),)+c.outer[1:]),
                  replace(c,outer=(replace(c.outer[0],fold=fold('01-19','01-20','01-24')),)+c.outer[1:])):
            with self.assertRaises(ValueError):
                plan_evaluation(v)

    def test_purge_and_missing_labels(self):
        p = plan_evaluation(config())
        b,d,s,l = fixture(n=8,day=day('01-19'))
        boundary = pd.Timestamp(p.outer[0].first_test_open_ns,unit='ns',tz='UTC')
        deadline = pd.Timestamp('2024-01-19 10:30',tz='Asia/Kolkata')
        b.loc[3,'available_at'] = boundary
        o = OutcomeSpec(1,deadline,boundary+pd.Timedelta(1,unit='s'))
        f = run(b,d,s,l,o)
        z = training_eligibility(f,p,outer_index=0,inner_index=None,bars=b,decisions=d,context=None)
        self.assertEqual(z.training_state.tolist(),['eligible','eligible',
            'purged_at_test_boundary','label_unavailable','eligible','eligible',
            'eligible','label_unavailable'])
        self.assertEqual(z.index.tolist(),f.X.index.tolist())
        self.assertEqual(f.scheduled_count,375)
        b.loc[3,'available_at'] = boundary-pd.Timedelta(1,unit='ns')
        g = run(b,d,s,l,o)
        self.assertEqual(training_eligibility(g,p,outer_index=0,inner_index=None,bars=b,decisions=d,context=None)
                         .training_state.iat[2],'eligible')

    def test_scope_and_mutation(self):
        p = plan_evaluation(config())
        b,d,s,l = fixture(n=8,day=day('01-19'))
        deadline = pd.Timestamp('2024-01-19 10:30',tz='Asia/Kolkata')
        o = OutcomeSpec(1,deadline,deadline)
        f = run(b,d,s,l,o)
        for oi,ii in ((True,None),(3,None),(0,True),(0,0)):
            with self.assertRaises(ValueError):
                training_eligibility(f,p,outer_index=oi,inner_index=ii,bars=b,decisions=d,context=None)
        f.labels.iloc[0,f.labels.columns.get_loc('target')] = 0
        with self.assertRaises(ValueError):
            training_eligibility(f,p,outer_index=0,inner_index=None,bars=b,decisions=d,context=None)
        no = run(b,d,s,l)
        with self.assertRaises(ValueError):
            training_eligibility(no,p,outer_index=0,inner_index=None,bars=b,decisions=d,context=None)

    def test_outcome_spec_binding(self):
        p = plan_evaluation(config())
        b,d,s,l = fixture(n=8,day=day('01-19'))
        deadline = pd.Timestamp('2024-01-19 10:30',tz='Asia/Kolkata')
        b.loc[1,'available_at'] = deadline
        o = OutcomeSpec(1,deadline,deadline)
        f = run(b,d,s,l,o)
        def select(v):
            return training_eligibility(v,p,outer_index=0,inner_index=None,bars=b,decisions=d,context=None)
        self.assertEqual(select(f).training_state.iat[0],'eligible')
        for bad in (replace(o,deadline=b.timestamp.iat[0]),
                    replace(o,evaluation_asof=d.cutoff.iat[-1]),
                    replace(o,evaluation_asof=deadline-pd.Timedelta(1,unit='ns')),
                    replace(o,horizon_minutes=5758),
                    replace(o,deadline=deadline.tz_localize(None))):
            with self.assertRaises(ValueError):
                select(replace(f,outcome_spec=bad))
        # Inclusive deadline and evaluation instant.
        b.loc[1,'available_at'] = b.timestamp.iat[1]
        exact = OutcomeSpec(1,b.timestamp.iat[1],b.timestamp.iat[1])
        self.assertEqual(training_eligibility(run(b,d.iloc[:1],s,l,exact),p,
            outer_index=0,inner_index=None,bars=b,decisions=d.iloc[:1],context=None)
            .training_state.iat[0],'eligible')

    def test_origin_provenance_binding(self):
        p = plan_evaluation(config())
        b,d,s,l = fixture(n=8,day=day('01-19'))
        deadline = pd.Timestamp('2024-01-19 10:30',tz='Asia/Kolkata')
        o = OutcomeSpec(1,deadline,deadline)
        f = run(b,d,s,l,o)
        changed = b.copy()
        changed.loc[0,'version_id'] = 'different'
        missing = run(b.iloc[1:],d,s,l,o)
        other = run(changed,d,s,l,o)
        for g,witness in ((missing,b.iloc[1:]),(other,changed)):
            with self.assertRaises(ValueError):
                training_eligibility(replace(g,labels=f.labels,label_hash=f.label_hash),
                    p,outer_index=0,inner_index=None,bars=witness,decisions=d,context=None)
        meta = dict(f.provenance)['decisions']
        meta.loc[meta.index[0],'bar_version_id'] = 'tampered'
        with self.assertRaises(ValueError):
            training_eligibility(f,p,outer_index=0,inner_index=None,bars=b,decisions=d,context=None)

    def test_fresh_hash_semantic_rejections(self):
        p = plan_evaluation(config())
        b,d,s,l = fixture(n=8,day=day('01-19'))
        deadline = pd.Timestamp('2024-01-19 10:30',tz='Asia/Kolkata')
        o = OutcomeSpec(1,deadline,deadline)
        f = run(b,d,s,l,o)
        def select(v):
            return training_eligibility(v,p,outer_index=0,inner_index=None,bars=b,decisions=d,context=None)
        x = f.X.copy()
        x['target'] = f.labels.target.array.copy()
        hashes = tuple((n,table_digest(x) if n=='X' else h)
                       for n,h in f.feature_hashes)
        with self.assertRaises(ValueError):
            select(replace(f,X=x,feature_hashes=hashes))
        invalid = [f.labels.drop(columns='target')]
        for name,value in (('target',pd.NA),('target',0),
                           ('outcome_available_at',pd.NaT),
                           ('outcome_available_at',b.timestamp.iat[0]),
                           ('dependency_version_ids',('b0','bad')),
                           ('future_return',0.0)):
            z = f.labels.copy()
            z.iat[0,z.columns.get_loc(name)] = value
            invalid.append(z)
        for z in invalid:
            with self.assertRaises(ValueError):
                select(replace(f,labels=z,label_hash=table_digest(z)))

    def test_empty_and_plan_integrity(self):
        p = plan_evaluation(config())
        b,d,s,l = fixture(n=8,day=day('01-19'))
        deadline = pd.Timestamp('2024-01-19 10:30',tz='Asia/Kolkata')
        f = run(b,d.iloc[:0],s,l,OutcomeSpec(1,deadline,deadline))
        z = training_eligibility(f,p,outer_index=0,inner_index=None,bars=b,
                                 decisions=d.iloc[:0],context=None)
        self.assertTrue(z.empty)
        self.assertEqual(str(z.eligible.dtype),'boolean')
        with self.assertRaises(ValueError):
            training_eligibility(f,replace(p,calibration_days=()),outer_index=0,
                                 inner_index=None,bars=b,decisions=d.iloc[:0],context=None)

    def test_mixed_builds_release_prices_and_predictors(self):
        p = plan_evaluation(config())
        boundary = pd.Timestamp(p.outer[0].first_test_open_ns,unit='ns',tz='UTC')
        for minutes in (1,5):
            b,d,s,l = fixture(minutes,n=6,day=day('01-19'))
            o = OutcomeSpec(minutes,b.timestamp.iat[2],boundary)
            f = run(b,d,s,l,o)
            delayed = b.copy()
            delayed.loc[2,'available_at'] = boundary
            g = run(delayed,d,s,l,o)
            def select(v,witness):
                return training_eligibility(v,p,outer_index=0,inner_index=None,
                                            bars=witness,decisions=d,context=None)
            self.assertEqual(select(g,delayed).training_state.iat[1],
                             'purged_at_test_boundary')
            with self.assertRaises(ValueError):
                select(replace(g,labels=f.labels,label_hash=f.label_hash),delayed)
            # Same keys and versions, different represented prices.
            reverse = b.copy()
            for col in ('open','high','low','close'):
                reverse[col] = b[col].to_numpy()[::-1]
            h = run(reverse,d,s,l,o)
            with self.assertRaises(ValueError):
                select(replace(f,labels=h.labels,label_hash=h.label_hash),b)
            missing = run(b.iloc[1:],d,s,l,o)
            hashes = tuple((n,dict(missing.feature_hashes)['X'] if n=='X' else v)
                           for n,v in f.feature_hashes)
            with self.assertRaises(ValueError):
                select(replace(f,X=missing.X,feature_hashes=hashes),b)

    def test_replay_binds_all_tables_and_requires_witness(self):
        p = plan_evaluation(config())
        b,d,s,l = fixture(n=6,day=day('01-19'))
        deadline = pd.Timestamp('2024-01-19 10:30',tz='Asia/Kolkata')
        o = OutcomeSpec(1,deadline,deadline)
        f = run(b,d,s,l,o)
        def select(v):
            return training_eligibility(v,p,outer_index=0,inner_index=None,
                                        bars=b,decisions=d,context=None)
        with self.assertRaises(TypeError):
            training_eligibility(f,p,outer_index=0,inner_index=None)
        # Recompute a fingerprint after a change in each provenance table;
        # the raw-input witness, rather than that hash, decides validity.
        for name,table in f.provenance:
            modified = table.copy()
            modified['unexpected'] = 1
            tables = tuple((n,modified if n==name else z) for n,z in f.provenance)
            hashes = tuple((n,table_digest(modified) if n==name else h)
                           for n,h in f.feature_hashes)
            with self.assertRaises(ValueError):
                select(replace(f,provenance=tables,feature_hashes=hashes))
        # A consistently changed target and return must still fail replay.
        z = f.labels.copy()
        for col,value in (('origin_close',105.),('target_close',104.),
                          ('future_return',-1/105),('movement',-1),('target',0)):
            z.iat[0,z.columns.get_loc(col)] = value
        with self.assertRaises(ValueError):
            select(replace(f,labels=z,label_hash=table_digest(z)))
        self.assertEqual(select(f).training_state.iat[0],'eligible')
    def test_canonical_nanosecond_boundary(self):
        p = plan_evaluation(config())
        for minutes in (1,5):
            for inner in (None,0):
                fold = p.outer[0] if inner is None else p.inner[0][inner]
                altered = replace(fold,first_test_open_ns=np.float64(fold.first_test_open_ns))
                if inner is None:
                    supplied = replace(p,outer=(altered,)+p.outer[1:])
                else:
                    supplied = replace(p,inner=((altered,)+p.inner[0][1:],)+p.inner[1:])
                self.assertEqual(supplied,p)
                boundary = pd.Timestamp(fold.first_test_open_ns,unit='ns',tz='UTC')
                for offset in (-1,0,1):
                    b,d,s,l = fixture(minutes,n=6,day=fold.train_days[-1])
                    b.loc[2,'available_at'] = boundary+pd.Timedelta(offset,unit='ns')
                    o = OutcomeSpec(minutes,b.timestamp.iat[2],boundary+pd.Timedelta(1,unit='ns'))
                    f = run(b,d,s,l,o)
                    result = training_eligibility(f,supplied,outer_index=0,inner_index=inner,
                                    bars=b,decisions=d,context=None)
                    expected = 'eligible' if offset<0 else 'purged_at_test_boundary'
                    self.assertEqual(result.training_state.iat[1],expected)

    def test_exact_original_label_identity(self):
        p = plan_evaluation(config())
        for minutes in (1,5):
            b,d,s,l = fixture(minutes,n=6,day=day('01-19'))
            deadline = pd.Timestamp('2024-01-19 10:30',tz='Asia/Kolkata')
            o = OutcomeSpec(minutes,deadline,deadline)
            a = pd.Index([2**53+1,1,'id',3,4,5],dtype=object,name='caller_row')
            z = pd.Index([np.float64(2**53),1,'id',3,4,5],dtype=object,name='caller_row')
            for left,right in ((a,z),
                (pd.Index([(a[0],'x'),(1,'x'),('id','x'),(3,'x'),(4,'x'),(5,'x')],
                          dtype=object,tupleize_cols=False),
                 pd.Index([(z[0],'x'),(1,'x'),('id','x'),(3,'x'),(4,'x'),(5,'x')],
                          dtype=object,tupleize_cols=False)),
                (pd.MultiIndex(levels=[a,pd.Index(['x'])],
                               codes=[list(range(6)),[0]*6],names=['row','group']),
                 pd.MultiIndex(levels=[z,pd.Index(['x'])],
                               codes=[list(range(6)),[0]*6],names=['row','group']))):
                d.index = left
                f = run(b,d,s,l,o)
                other = d.copy()
                other.index = right
                g = run(b,other,s,l,o)
                self.assertEqual(f.feature_hashes,g.feature_hashes)
                self.assertEqual(f.label_hash,g.label_hash)
                with self.assertRaises(ValueError):
                    training_eligibility(g,p,outer_index=0,inner_index=None,
                                         bars=b,decisions=d,context=None)
                result = training_eligibility(f,p,outer_index=0,inner_index=None,
                                              bars=b,decisions=d,context=None)
                self.assertEqual(len(result),6)
            for index in (pd.Index([1,1,2,2,3,3]),
                          pd.MultiIndex.from_tuples([('a',1)]*6),
                          pd.date_range('2024-01-01',periods=6,tz='UTC')):
                d.index = index
                f = run(b,d,s,l,o)
                self.assertEqual(len(training_eligibility(f,p,outer_index=0,
                    inner_index=None,bars=b,decisions=d,context=None)),6)

    def test_timestamp_label_offset_identity(self):
        p = plan_evaluation(config())
        stamp = pd.Timestamp('2024-01-19 12:00:00',tz='UTC')
        west = stamp.tz_convert(timezone(timedelta(hours=-6),'CST'))
        east = stamp.tz_convert(timezone(timedelta(hours=8),'CST'))
        self.assertEqual(west,east)
        self.assertNotEqual(west.utcoffset(),east.utcoffset())
        for minutes in (1,5):
            b,d,s,l = fixture(minutes,n=6,day=day('01-19'))
            deadline = pd.Timestamp('2024-01-19 10:30',tz='Asia/Kolkata')
            o = OutcomeSpec(minutes,deadline,deadline)
            for a,z in ((west,east),(east,west)):
                d.index = pd.Index([a,1,'id',3,4,5],dtype=object,name='row')
                other = d.copy()
                other.index = pd.Index([z,1,'id',3,4,5],dtype=object,name='row')
                f,g = run(b,d,s,l,o),run(b,other,s,l,o)
                self.assertEqual(f.feature_hashes,g.feature_hashes)
                self.assertEqual(f.label_hash,g.label_hash)
                with self.assertRaises(ValueError):
                    training_eligibility(g,p,outer_index=0,inner_index=None,
                                         bars=b,decisions=d,context=None)
                self.assertEqual(len(training_eligibility(f,p,outer_index=0,
                    inner_index=None,bars=b,decisions=d,context=None)),6)
            # Same fixed-offset name but different empty datetime dtypes.
            d.index = pd.DatetimeIndex([west]*6,name='row')
            other = d.copy()
            other.index = pd.DatetimeIndex([east]*6,name='row')
            f = run(b,d.iloc[:0],s,l,o)
            g = run(b,other.iloc[:0],s,l,o)
            with self.assertRaises(ValueError):
                training_eligibility(g,p,outer_index=0,inner_index=None,
                                     bars=b,decisions=d.iloc[:0],context=None)
            self.assertTrue(training_eligibility(f,p,outer_index=0,
                inner_index=None,bars=b,decisions=d.iloc[:0],context=None).empty)

    def test_submicrosecond_offset_identity(self):
        from research_evaluation import _offset_token
        for n in (0,1,-1,999,-999,1000,-1000,
                  3600000000001,3600000000002,-3600000000001,-3600000000002):
            self.assertEqual(_offset_token(pd.Timedelta(n,unit='ns')),n)
        for n in (-3600000001,-1,0,1,3600000001):
            self.assertEqual(_offset_token(timedelta(microseconds=n)),n*1000)
            self.assertEqual(_offset_token(pd.Timedelta(n,unit='us')),n*1000)
        for unit in ('s','ms','us','ns'):
            self.assertEqual(_offset_token(pd.Timedelta(1,unit='s').as_unit(unit)),10**9)
        self.assertIsNone(_offset_token(None))
        with self.assertRaises(ValueError):
            _offset_token(1)
        p = plan_evaluation(config())
        stamp = pd.Timestamp('2024-01-19 12:00:00',tz='UTC').as_unit('ns')
        for minutes in (1,5):
            b,d,s,l = fixture(minutes,n=6,day=day('01-19'))
            deadline = pd.Timestamp('2024-01-19 10:30',tz='Asia/Kolkata')
            o = OutcomeSpec(minutes,deadline,deadline)
            for sign in (1,-1):
                offsets = [sign*(3600000000000+i) for i in (1,2)]
                a,z = [stamp.tz_convert(timezone(pd.Timedelta(n,unit='ns'),'CST'))
                       for n in offsets]
                self.assertEqual([a.utcoffset().value,z.utcoffset().value],offsets)
                left = pd.Index([a,1,'id',3,4,5],dtype=object,name='caller')
                right = pd.Index([z,1,'id',3,4,5],dtype=object,name='caller')
                pairs = (
                    (left,right),
                    (pd.Index([(v,'x') for v in left],dtype=object,tupleize_cols=False),
                     pd.Index([(v,'x') for v in right],dtype=object,tupleize_cols=False)),
                    (pd.MultiIndex(levels=[left,pd.Index(['x'])],
                                   codes=[list(range(6)),[0]*6],names=['row','group']),
                     pd.MultiIndex(levels=[right,pd.Index(['x'])],
                                   codes=[list(range(6)),[0]*6],names=['row','group'])),
                    (pd.DatetimeIndex([a]*6,name='row')[:0],
                     pd.DatetimeIndex([z]*6,name='row')[:0]))
                for li,ri in pairs:
                    raw = d.iloc[:len(li)].copy()
                    raw.index = li
                    other = raw.copy()
                    other.index = ri
                    f,g = run(b,raw,s,l,o),run(b,other,s,l,o)
                    self.assertEqual(f.feature_hashes,g.feature_hashes)
                    self.assertEqual(f.label_hash,g.label_hash)
                    for genuine,witness,mixed in ((f,raw,g),(g,other,f)):
                        self.assertEqual(len(training_eligibility(genuine,p,outer_index=0,
                            inner_index=None,bars=b,decisions=witness,context=None)),len(witness))
                        with self.assertRaises(ValueError):
                            training_eligibility(mixed,p,outer_index=0,inner_index=None,
                                                 bars=b,decisions=witness,context=None)
