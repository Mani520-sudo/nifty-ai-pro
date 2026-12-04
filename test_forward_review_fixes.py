"""Synthetic review regression cases; no real credentials or provider requests."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import Mock, patch
from forward_budget import Blocked, RESERVATION
from forward_production import verify_receipt_settlement, production_plan
from forward_production_budget import ProductionBudget, ProtectedBudget
from forward_witness import line, replay
from pilot_budget import digest, encoded
from warehouse_fetch import fetch


class ReviewFixTests(unittest.TestCase):
    def test_pending_last_receipt_cannot_report_success(self):
        # Reproduce the durable state after a final receipt was stored but its
        # account reservation was not settled. No real process or broker.
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'account.sqlite'
            evidence='a'*64
            with closing(sqlite3.connect(path)) as db, db:
                db.executescript("""
                    CREATE TABLE production_identity(purpose TEXT);
                    INSERT INTO production_identity VALUES ('v1.2-single-forward-allocation');
                    CREATE TABLE forward_policy(id INTEGER,evidence TEXT,legacy_total TEXT);
                    CREATE TABLE holds(source TEXT);
                    CREATE TABLE cooldowns(source TEXT);
                    CREATE TABLE reservations(settled INTEGER);
                    CREATE TABLE forward_attempts(id INTEGER PRIMARY KEY,day TEXT,minutes INTEGER,
                        bytes INTEGER,outcome TEXT,receipt_sha256 TEXT);
                """)
                db.execute("INSERT INTO forward_policy VALUES (1,?,'UNKNOWN')",(evidence,))
            path.chmod(0o600)
            account=ProductionBudget(path,evidence)
            _,jobs=production_plan()
            for job in jobs[:-1]:
                ident=account.reserve(str(job.day),job.minutes)
                account.finish(ident,'success',100,'b'*64)
            last=jobs[-1]
            account.reserve(str(last.day),last.minutes)
            budget=ProtectedBudget(account,Path(root)/'unused',lambda:None)
            # Exercise reconciliation on actual SQL; OS witness enforcement is
            # deliberately stubbed here, and must be tested on intended filesystem.
            from contextlib import nullcontext
            with patch.object(budget,'guard',side_effect=nullcontext):
                with self.assertRaises(Blocked):
                    verify_receipt_settlement(Mock(),budget,last,{'status':'candidate'})

    def test_receipt_hash_mismatch_rejected(self):
        _,jobs=production_plan()
        job=jobs[0]
        receipt={'status':'candidate','job':job.key}
        budget=Mock()
        budget.settled.return_value={(str(job.day),job.minutes):'0'*64}
        ledger=Mock()
        with self.assertRaises(Blocked):
            verify_receipt_settlement(ledger,budget,job,receipt)
        ledger.raw.assert_not_called()
        budget.settled.return_value={(str(job.day),job.minutes):digest(encoded(receipt))}
        verify_receipt_settlement(ledger,budget,job,receipt)
        ledger.raw.assert_called_once_with(receipt)

    def test_witness_requires_receipt_digest(self):
        evidence='a'*64
        text=line({'transition':evidence,'version':2})+line(
            {'event':'reserve','id':1,'day':'2024-04-08','minutes':1})
        finish={'event':'finish','id':1,'outcome':'success','bytes':100}
        with self.assertRaises(Blocked): replay(text+line(finish),evidence,bind_receipts=True)
        finish['receipt_sha256']='b'*64
        self.assertEqual(replay(text+line(finish),evidence,bind_receipts=True)[0][-1],'b'*64)

    def test_expired_after_reservation_no_transport(self):
        _,jobs=production_plan()
        journal=Mock()
        journal.receipt.return_value=None
        journal.job_outcome.return_value=None
        journal.reserve.return_value=(1,RESERVATION-1,1)
        opener=Mock()
        with self.assertRaises(Blocked):
            fetch(journal,jobs[0],'synthetic-token',opener=opener,
                  approval_check=lambda:None,
                  pre_dispatch_check=Mock(side_effect=Blocked('approval expired')))
        journal.reserve.assert_called_once()
        opener.open.assert_not_called()
        journal.finish.assert_not_called() # reservation retained pessimistically

    def test_transitive_intraday_dependency_in_plan(self):
        plan,_=production_plan()
        self.assertIn('intraday_pilot.py',plan['engine'])


if __name__=='__main__': unittest.main()
