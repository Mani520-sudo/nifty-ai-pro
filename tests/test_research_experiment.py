"""Deterministic synthetic trial orchestration and score checks."""
import unittest
from dataclasses import replace
from math import log
from datetime import timedelta, timezone
from unittest.mock import patch

import research_experiment as engine

import pandas as pd
import numpy as np

from research_experiment import (Budget,Trial,run_experiment,_losses)
from research_models import ModelSpec
from test_research_preprocess import recipe,window
from test_research_models import mixed,MODELS
from test_research_evaluation import config


BUDGET = Budget(4,12,500,16)


def trial(minutes=1,inner=None):
    train = '01-19' if inner is None else '01-04'
    test = '01-23' if inner is None else '01-08'
    return Trial(0,inner,(mixed(window(train,minutes,n=12)),),
        (window(test,minutes),),pd.Timestamp('2024-01-23 09:15',tz='Asia/Kolkata'),
        pd.Timestamp('2024-01-23 15:30',tz='Asia/Kolkata'))


def run(trials,minutes=1,models=MODELS,budget=BUDGET):
    return run_experiment(trials,recipe=recipe(minutes),evaluation_spec=config(),
                          models=models,budget=budget)


class ExperimentTests(unittest.TestCase):
    def test_score_oracle(self):
        b,l = _losses(np.array([0,1]),np.array([.25,.75]))
        self.assertEqual(b,.0625)
        self.assertAlmostEqual(l,-log(.75))
        self.assertEqual(_losses([],[]),(None,None))
        b,l = _losses([1,0],[0.,1.])
        self.assertEqual(b,1.)
        self.assertTrue(np.isfinite(l))

    def test_combined_fold_and_coverage(self):
        for minutes in (1,5):
            t = trial(minutes)
            x = run((t,),minutes)
            self.assertFalse(x.real_training_authorized)
            self.assertEqual(len(x.planned_folds),12)
            self.assertEqual(x.requested_folds,((0,None),))
            self.assertEqual(x.reserved_attempts,3)
            r = x.results[0]
            self.assertEqual(r.status,'completed',r.error)
            self.assertEqual(len(r.outcomes),6)
            f = r.scores[0]
            self.assertEqual(f.ready_labels,5)
            self.assertEqual(f.supplied,6)
            self.assertEqual(f.scored,5)
            self.assertEqual(f.scheduled,2*375//minutes)
            p = r.predictions.predictions[0].probabilities.p_up.iat[0]
            self.assertAlmostEqual(f.brier,(1-p)**2)
            self.assertAlmostEqual(f.log_loss,-log(p))
            self.assertEqual(f.brier,f.paired_frequency_brier)
            self.assertGreater(len(x.blockers),0)

    def test_scoring_asof_no_prediction_feedback(self):
        t = trial()
        f = run((t,))
        # Only the outcome evaluation vintage changes.
        early = replace(t,score_asof=t.evaluation[0].decisions.cutoff.iat[-1])
        g = run((early,))
        self.assertEqual(g.results[0].status,'completed',g.results[0].error)
        self.assertEqual([v.digest for v in f.results[0].predictions.predictions],
                         [v.digest for v in g.results[0].predictions.predictions])
        # Earlier than all decision cutoffs is not a valid P2 vintage.
        bad = run((replace(t,score_asof=t.train_asof),))
        self.assertEqual(bad.results[0].status,'failed')
        self.assertEqual(bad.reserved_attempts,3)

    def test_budgets_order_and_scope(self):
        t,u = trial(),trial(inner=0)
        a = run((t,u),models=(MODELS[0],))
        self.assertEqual(a.requested_folds,((0,0),(0,None)))
        self.assertTrue(all(r.status=='completed' for r in a.results))
        for trials,b in (((t,t),BUDGET),((t,),replace(BUDGET,max_model_attempts=2)),
                         ((t,),replace(BUDGET,max_input_rows=1)),
                         ((t,),replace(BUDGET,max_windows=1)),
                         ((replace(t,outer_index=True),),BUDGET),
                         ((replace(t,training=t.evaluation),),BUDGET)):
            with self.assertRaises(ValueError):
                run(trials,budget=b)
        with self.assertRaises(ValueError):
            run((t,),budget=replace(BUDGET,max_trials=True))

    def test_missing_and_failed_models(self):
        t = trial()
        one = replace(t,training=(window('01-19'),))
        r = run((one,)).results[0]
        self.assertEqual(r.status,'completed',r.error)
        self.assertEqual(r.scores[1].status,'insufficient_classes')
        self.assertEqual(r.scores[1].scored,0)
        self.assertIsNone(r.scores[1].log_loss)
        empty = run((replace(one,evaluation=()),)).results[0]
        self.assertEqual(empty.status,'completed',empty.error)
        self.assertEqual(empty.scores[0].supplied,0)
        self.assertEqual(empty.scores[0].scheduled,750)
        self.assertIsNone(empty.scores[0].brier)

    def test_cross_trial_snapshot_consistency(self):
        for minutes in (1,5):
            first = trial(minutes,inner=0)
            w = first.evaluation[0]
            reversed_bars = w.bars.copy()
            for col in ('open','high','low','close'):
                reversed_bars[col] = w.bars[col].to_numpy()[::-1]
            second = replace(first,outer_index=1,
                             evaluation=(replace(w,bars=reversed_bars),))
            with self.assertRaisesRegex(ValueError,'inconsistent reused window'):
                run((first,second),minutes,models=(MODELS[0],))
            same = replace(first,outer_index=1)
            out = run((same,first),minutes,models=(MODELS[0],))
            self.assertEqual([r.status for r in out.results],['completed']*2)
            pd.testing.assert_frame_equal(out.results[0].outcomes,out.results[1].outcomes)
            # A decision prefix can grow while the raw market evidence stays fixed.
            shorter = replace(same,evaluation=(replace(w,decisions=w.decisions.iloc[:3]),))
            out = run((shorter,first),minutes,models=(MODELS[0],))
            pd.testing.assert_frame_equal(out.results[0].outcomes.iloc[:3],
                                          out.results[1].outcomes)
            # The same window may reappear in a later expanding training role.
            first = trial(minutes)
            w = first.evaluation[0]
            changed = w.bars.copy()
            for col in ('open','high','low','close'):
                changed[col] = w.bars[col].to_numpy()[::-1]
            later = replace(first,outer_index=1,training=(replace(w,bars=changed),),
                evaluation=(window('01-29',minutes),),
                train_asof=pd.Timestamp('2024-01-29 09:15',tz='Asia/Kolkata'),
                score_asof=pd.Timestamp('2024-01-29 15:30',tz='Asia/Kolkata'))
            with self.assertRaisesRegex(ValueError,'inconsistent reused window'):
                run((first,later),minutes,models=(MODELS[0],))
            intact = run((first,replace(later,training=(w,))),minutes,models=(MODELS[0],))
            self.assertEqual([r.status for r in intact.results],['completed']*2)

    def test_captured_inputs_survive_interstage_caller_edits(self):
        for minutes in (1,5):
            t = trial(minutes)
            intact = run((t,),minutes)
            w = t.evaluation[0]
            original = engine._evaluation_outcomes
            def mutate_after_prediction(*args,**kwargs):
                for col in ('open','high','low','close'):
                    w.bars[col] = w.bars[col].to_numpy()[::-1]
                return original(*args,**kwargs)
            with patch.object(engine,'_evaluation_outcomes',side_effect=mutate_after_prediction):
                changed = run((t,),minutes)
            pd.testing.assert_frame_equal(intact.results[0].outcomes,changed.results[0].outcomes)
            self.assertEqual(intact.results[0].scores,changed.results[0].scores)
            t = trial(minutes)
            w = t.evaluation[0]
            prefix = w.decisions.iloc[:3].copy()
            t = replace(t,evaluation=(replace(w,decisions=prefix),))
            original = engine._preflight
            def mutate_after_preflight(*args,**kwargs):
                admitted = original(*args,**kwargs)
                for i in range(3,6):
                    prefix.loc[i] = w.decisions.loc[i]
                return admitted
            with patch.object(engine,'_preflight',side_effect=mutate_after_preflight):
                result = run((t,),minutes,budget=Budget(1,3,33,2))
            self.assertEqual(result.input_rows,33)
            self.assertEqual(result.results[0].status,'completed',result.results[0].error)
            self.assertEqual(result.results[0].scores[0].supplied,3)
            self.assertEqual(len(prefix),6)

    def test_failed_trial_coverage_and_dispatch(self):
        for minutes in (1,5):
            t = trial(minutes)
            a,e = t.training[0],t.evaluation[0]
            empty = a.decisions.iloc[:0]
            left = replace(t,training=(replace(a,bars=a.bars.iloc[:0],decisions=empty),))
            right = replace(t,training=(replace(a,bars=a.bars.iloc[:6],decisions=empty),),
                            evaluation=(replace(e,decisions=e.decisions.iloc[:0]),))
            x,y = run((left,),minutes),run((right,),minutes)
            self.assertEqual(x.input_rows,y.input_rows)
            for result,supplied in ((x,6),(y,0)):
                self.assertEqual(result.reserved_attempts,3)
                self.assertEqual(result.attempted_models,0)
                self.assertEqual(result.skipped_models,3)
                row = result.results[0]
                self.assertEqual(row.failure_stage,'preprocessing')
                self.assertEqual(sum(c.supplied for c in row.coverage if c.role=='evaluation'),supplied)
                self.assertEqual(sum(c.scheduled for c in row.coverage if c.role=='evaluation'),750//minutes)
                self.assertTrue(all(not a.attempted for a in row.attempts))
            bad = run((replace(t,score_asof=t.train_asof),),minutes)
            row = bad.results[0]
            self.assertEqual(row.failure_stage,'outcomes')
            self.assertEqual(bad.attempted_models,3)
            self.assertEqual(len(row.predictions.predictions),3)
            self.assertEqual(len(row.coverage),len(row.predictions.prepared.coverage))
            # Explicit dispatch failure preserves earlier results and later skips.
            original = engine._predict
            def fail_second(prepared,model):
                if model.model_id=='logistic':
                    raise ValueError('synthetic dispatch failure')
                return original(prepared,model)
            with patch.object(engine,'_predict',side_effect=fail_second):
                bad = run((t,),minutes)
            row = bad.results[0]
            self.assertEqual(row.failure_stage,'prediction')
            self.assertEqual(bad.attempted_models,2)
            self.assertEqual(bad.skipped_models,1)
            self.assertEqual(len(row.predictions.predictions),1)
            self.assertEqual([v.status for v in row.attempts],
                             ['ok','dispatch_failed','not_dispatched'])

    def test_verified_eligibility_survives_preparation_failure(self):
        for minutes in (1,5):
            t = trial(minutes)
            a,e = t.training[0],t.evaluation[0]
            invalid = e.bars.copy()
            invalid.loc[0,'low'] = 10000
            def counts(row):
                return [(c.supplied,c.eligible) for c in row.coverage
                        if c.role=='train' and c.present]
            for train,expected in ((a,(12,11)),
                                   (replace(a,bars=a.bars.iloc[:0]),(12,0)),
                                   (replace(a,decisions=a.decisions.iloc[:0]),(0,0))):
                bad = run((replace(t,training=(train,),
                            evaluation=(replace(e,bars=invalid),)),),minutes)
                row = bad.results[0]
                self.assertEqual(row.status,'failed')
                self.assertEqual(row.failure_stage,'preprocessing')
                self.assertEqual(counts(row),[expected])
                self.assertEqual(bad.attempted_models,0)
            # A later training window fails before replay; its count stays unknown.
            early = mixed(window('01-18',minutes,n=12))
            bad_bars = a.bars.copy()
            bad_bars.loc[0,'low'] = 10000
            row = run((replace(t,training=(replace(a,bars=bad_bars),early)),),
                      minutes).results[0]
            self.assertEqual(counts(row),[(12,11),(12,None)])
            self.assertEqual(row.failure_stage,'preprocessing')

    def test_partial_outcomes_and_scoring_failure(self):
        from research_dataset import table_digest
        for minutes in (1,5):
            t = trial(minutes)
            first = t.evaluation[0]
            later = window('01-24',minutes)
            control = run((t,),minutes).results[0]
            self.assertTrue(control.outcomes_complete)
            self.assertEqual([v.status for v in control.outcome_windows],
                             ['completed','absent'])
            both = replace(t,evaluation=(later,first))
            row = run((both,),minutes).results[0]
            self.assertEqual(row.failure_stage,'outcomes')
            self.assertFalse(row.outcomes_complete)
            self.assertEqual(row.scores,())
            pd.testing.assert_frame_equal(row.outcomes,control.outcomes)
            self.assertEqual(row.outcome_hash,table_digest(row.outcomes))
            self.assertEqual([v.status for v in row.outcome_windows],['completed','failed'])
            self.assertEqual((row.outcome_windows[0].rows,row.outcome_windows[0].ready),(6,5))
            self.assertEqual(row.outcome_windows[0].digest,control.outcome_hash)
            row = run((replace(both,score_asof=t.train_asof),),minutes).results[0]
            self.assertEqual([v.status for v in row.outcome_windows],['failed','not_processed'])
            self.assertFalse(row.outcomes_complete)
            self.assertIsNone(row.outcomes)
            self.assertIsNone(row.outcome_hash)
            full = replace(both,score_asof=pd.Timestamp('2024-01-24 15:30',tz='Asia/Kolkata'))
            with patch.object(engine,'_scores',side_effect=ValueError('scoring failure')):
                row = run((full,),minutes).results[0]
            self.assertEqual(row.failure_stage,'scoring')
            self.assertTrue(row.outcomes_complete)
            self.assertEqual(len(row.outcomes),12)
            self.assertEqual(row.outcome_hash,table_digest(row.outcomes))
            self.assertEqual(row.scores,())
            self.assertEqual([v.status for v in row.outcome_windows],['completed']*2)
            empty_first = replace(first,decisions=first.decisions.iloc[:0])
            row = run((replace(t,evaluation=(later,empty_first)),),minutes).results[0]
            self.assertEqual(row.failure_stage,'outcomes')
            self.assertFalse(row.outcomes_complete)
            self.assertIsNotNone(row.outcomes)
            self.assertTrue(row.outcomes.empty)
            self.assertEqual(row.outcome_hash,table_digest(row.outcomes))
            self.assertEqual(row.outcome_windows[0].rows,0)
            self.assertEqual(row.outcome_windows[0].status,'completed')

    def test_empty_timezone_dtype_identity(self):
        for minutes in (1,5):
            first = trial(minutes,inner=0)
            w = first.evaluation[0]
            def empty_bars(hours):
                b = w.bars.iloc[:0].copy()
                tz = timezone(timedelta(hours=hours),'CST')
                for c in ('timestamp','available_at'):
                    b[c] = b[c].dt.tz_convert(tz)
                return b
            left = replace(first,evaluation=(replace(w,bars=empty_bars(8)),))
            right = replace(first,outer_index=1,evaluation=(replace(w,bars=empty_bars(-6)),))
            with self.assertRaisesRegex(ValueError,'inconsistent reused window'):
                run((left,right),minutes,models=(MODELS[0],))
            intact = run((left,replace(left,outer_index=1)),minutes,models=(MODELS[0],))
            self.assertTrue(all(z.status=='completed' for z in intact.results))
