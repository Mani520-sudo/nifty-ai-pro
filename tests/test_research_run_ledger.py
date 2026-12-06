import copy
import multiprocessing as mp
import os
import math
import sqlite3
import threading
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path
from contextlib import closing

import research_run_ledger as ledger


def manifest():
    return dict(version=ledger.VERSION,scope='synthetic-only',recipe_sha256='a'*64,
                input_sha256='b'*64,runtime_sha256='c'*64,code_sha256='d'*64,
                folds=[[0,0],[0,None]],models=['frequency','logistic'],max_attempts=4)


def result():
    return dict(scheduled=10,supplied=8,ready=6,predictions=7,scored=5,brier=.2,
                log_loss=.6,paired_frequency_brier=.2,paired_frequency_log_loss=.6,
                prediction_sha256='e'*64,outcome_sha256='f'*64)


def race(path, m, q):
    try:
        ledger.reserve(path,m,0,0,'frequency')
        q.put('reserved')
    except ValueError:
        q.put('rejected')


def crash_after_reserve(path, m):
    ledger.reserve(path,m,0,0,'frequency')
    os._exit(23)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'run.db'
        self.m = manifest()
        ledger.create(self.path,self.m)

    def test_create_once(self):
        with self.assertRaises(FileExistsError): ledger.create(self.path,self.m)
        self.assertEqual(ledger.inspect(self.path,self.m)['spent'],0)

    def test_reservation_survives_reopen(self):
        ledger.reserve(self.path,self.m,0,0,'frequency')
        self.assertEqual(ledger.inspect(self.path,self.m)['counts']['reserved'],1)
        with self.assertRaises(ValueError): ledger.reserve(self.path,self.m,0,0,'frequency')

    def test_terminal_immutable(self):
        ledger.reserve(self.path,self.m,0,0,'frequency')
        ledger.finish(self.path,self.m,0,0,'frequency',result=result())
        for kwargs in ({'result':result()},{'failure':'prediction'}):
            with self.assertRaises(ValueError): ledger.finish(self.path,self.m,0,0,'frequency',**kwargs)
        self.assertEqual(ledger.inspect(self.path,self.m)['counts']['completed'],1)

    def test_failure_spends_slot(self):
        ledger.reserve(self.path,self.m,0,None,'logistic')
        ledger.finish(self.path,self.m,0,None,'logistic',failure='interrupted')
        self.assertEqual(ledger.inspect(self.path,self.m)['spent'],1)
        with self.assertRaises(ValueError): ledger.reserve(self.path,self.m,0,None,'logistic')

    def test_unknown_and_unreserved(self):
        with self.assertRaises(ValueError): ledger.reserve(self.path,self.m,1,0,'frequency')
        with self.assertRaises(ValueError): ledger.finish(self.path,self.m,0,0,'frequency',result=result())
        self.assertEqual(ledger.inspect(self.path,self.m)['spent'],0)

    def test_manifest_mismatch_and_invalid(self):
        for k,v in [('input_sha256','0'*64),('scope','real'),('max_attempts',True),('folds',[[0,0],[0,0]])]:
            m=copy.deepcopy(self.m); m[k]=v
            with self.assertRaises(ValueError): ledger.inspect(self.path,m)

    def test_bad_result_does_not_finish(self):
        ledger.reserve(self.path,self.m,0,0,'frequency')
        for k,v in [('scored',4),('brier',float('nan')),('log_loss',36),('ready',True),('outcome_sha256','bad')]:
            r=result(); r[k]=v
            with self.assertRaises(ValueError): ledger.finish(self.path,self.m,0,0,'frequency',result=r)
        self.assertEqual(ledger.inspect(self.path,self.m)['counts']['reserved'],1)

    def test_concurrent_reservation(self):
        ctx=mp.get_context('spawn'); q=ctx.Queue()
        ps=[ctx.Process(target=race,args=(self.path,self.m,q)) for _ in range(2)]
        try:
            for p in ps: p.start()
            for p in ps: p.join(10)
            self.assertEqual([p.exitcode for p in ps],[0,0])
            self.assertEqual(sorted([q.get(timeout=2),q.get(timeout=2)]),['rejected','reserved'])
            self.assertEqual(ledger.inspect(self.path,self.m)['spent'],1)
        finally:
            for p in ps:
                if p.is_alive(): p.kill(); p.join()
            q.close(); q.join_thread()

    def test_budget_exact_slot_count(self):
        for cap in (0,3,5,96,True):
            m=copy.deepcopy(self.m); m['max_attempts']=cap
            with self.assertRaises(ValueError): ledger.create(self.path.with_name('other.db'),m)
            self.assertFalse(self.path.with_name('other.db').exists())

    def test_abrupt_exit_keeps_reservation_spent(self):
        p=mp.get_context('spawn').Process(target=crash_after_reserve,args=(self.path,self.m))
        try:
            p.start(); p.join(10)
            self.assertEqual(p.exitcode,23)
            self.assertEqual(ledger.inspect(self.path,self.m)['counts']['reserved'],1)
            with self.assertRaises(ValueError): ledger.reserve(self.path,self.m,0,0,'frequency')
        finally:
            if p.is_alive(): p.kill(); p.join()

    def test_atomic_publication(self):
        path=self.path.with_name('new.db')
        entered=threading.Event(); release=threading.Event(); errors=[]
        link=os.link
        def blocked_link(src,dst):
            entered.set()
            if not release.wait(5): raise RuntimeError('test timed out')
            return link(src,dst)
        def create():
            try: ledger.create(path,self.m)
            except BaseException as exc: errors.append(exc)
        with patch('research_run_ledger.os.link',side_effect=blocked_link):
            t=threading.Thread(target=create); t.start()
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaises(FileNotFoundError): ledger.inspect(path,self.m)
                with self.assertRaises(FileExistsError): ledger.create(path,self.m)
            finally:
                release.set(); t.join(5)
        self.assertFalse(t.is_alive()); self.assertEqual(errors,[])
        self.assertEqual(ledger.inspect(path,self.m)['spent'],0)
        self.assertFalse(path.with_name(path.name+'.initializing').exists())

    def test_failed_publication_preserves_staging(self):
        path=self.path.with_name('failed.db')
        with patch('research_run_ledger.os.link',side_effect=OSError('failure')):
            with self.assertRaises(OSError): ledger.create(path,self.m)
        staging=path.with_name(path.name+'.initializing')
        self.assertTrue(staging.exists()); self.assertFalse(path.exists())
        with self.assertRaises(FileExistsError): ledger.create(path,self.m)
        with self.assertRaises(ValueError): ledger.inspect(staging,self.m)

    def test_frequency_consistency_on_write_and_read(self):
        ledger.reserve(self.path,self.m,0,0,'frequency')
        for key in ('paired_frequency_brier','paired_frequency_log_loss'):
            r=result(); r[key]=.9
            with self.assertRaisesRegex(ValueError,'contradictory'): ledger.finish(self.path,self.m,0,0,'frequency',result=r)
        ledger.finish(self.path,self.m,0,0,'frequency',result=result())
        r=result(); r['paired_frequency_brier']=.3
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE dispatch SET result=? WHERE model='frequency' AND inner_i=0",(ledger._json(r),))
        with self.assertRaisesRegex(ValueError,'contradictory'): ledger.inspect(self.path,self.m)

    def test_log_loss_bounds(self):
        r=result(); r['log_loss']=r['paired_frequency_log_loss']=ledger.MAX_LOG_LOSS
        ledger._result(r,'frequency')
        for key in ('log_loss','paired_frequency_log_loss'):
            q=r.copy(); q[key]=math.nextafter(ledger.MAX_LOG_LOSS, math.inf)
            with self.assertRaisesRegex(ValueError,'invalid loss'): ledger._result(q,'logistic')

    def test_no_missing_file_creation(self):
        missing=self.path.with_name('missing.db')
        with self.assertRaises(Exception): ledger.inspect(missing,self.m)
        self.assertFalse(missing.exists())


if __name__=='__main__': unittest.main()
