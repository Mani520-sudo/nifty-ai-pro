import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from forward_budget import Blocked, ForwardBudget, RESERVATION, initialize_fixture

EVIDENCE = 'a' * 64


class ForwardBudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'usage.sqlite'
        with sqlite3.connect(self.path) as db:
            db.executescript("""CREATE TABLE fixture_identity(purpose TEXT);
                INSERT INTO fixture_identity VALUES ('synthetic-only');
                CREATE TABLE reservations(id INTEGER PRIMARY KEY, settled INTEGER);
                CREATE TABLE holds(source TEXT);
                CREATE TABLE cooldowns(source TEXT);""")
        initialize_fixture(self.path, EVIDENCE)
        self.budget = ForwardBudget(self.path,EVIDENCE)

    def test_scope_and_duplicate(self):
        with self.assertRaises(Blocked): self.budget.reserve('2026-04-08',1)
        with self.assertRaises(Blocked): self.budget.reserve('2024-04-08',True)
        attempt = self.budget.reserve('2024-04-08',1)
        self.budget.finish(attempt,'success',123)
        self.assertEqual(self.budget.totals(),(1,123))
        with self.assertRaises(Blocked): self.budget.reserve('2024-04-08',1)
        with self.assertRaises(Blocked): self.budget.finish(attempt,'success',0)

    def test_uncertain_bytes(self):
        for _ in range(2):
            attempt = self.budget.reserve('2024-04-08',1)
            self.budget.finish(attempt,'failed')
        self.assertEqual(self.budget.totals(),(2,2*RESERVATION))
        with self.assertRaises(Blocked): self.budget.reserve('2024-04-12',1)

    def test_crash_and_concurrency(self):
        def reserve():
            try: return ForwardBudget(self.path,EVIDENCE).reserve('2024-04-08',1)
            except Blocked: return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: reserve(),range(8)))
        self.assertEqual(sum(x is not None for x in results),1)
        self.assertEqual(self.budget.totals(),(1,RESERVATION))
        with self.assertRaises(Blocked): ForwardBudget(self.path,EVIDENCE).reserve('2024-04-12',5)

    def test_identity_and_no_duplicate_initialization(self):
        with self.assertRaises(Blocked): initialize_fixture(self.path,EVIDENCE)
        with self.assertRaises(Blocked): ForwardBudget(self.path,'b'*64)

    def test_missing(self):
        self.path.unlink()
        with self.assertRaises(FileNotFoundError): ForwardBudget(self.path,EVIDENCE)
        self.assertFalse(self.path.exists())

    def test_hold(self):
        with sqlite3.connect(self.path) as db: db.execute("INSERT INTO holds VALUES ('upstox')")
        with self.assertRaises(Blocked): self.budget.reserve('2024-04-08',1)

    def test_denial(self):
        attempt = self.budget.reserve('2024-04-08',1)
        self.budget.finish(attempt,'blocked',0)
        with self.assertRaises(Blocked): self.budget.reserve('2024-04-12',5)

    def test_operations(self):
        for day in (8,12,15,16):
            for interval in (1,5):
                for _ in range(3):
                    self.budget.finish(self.budget.reserve(f'2024-04-{day:02d}',interval),'failed',0)
        self.assertEqual(self.budget.totals(),(24,0))
        with self.assertRaises(Blocked): self.budget.reserve('2024-04-16',5)

    def test_reject_nonfixture(self):
        with sqlite3.connect(self.path) as db: db.execute("UPDATE fixture_identity SET purpose='live'")
        with self.assertRaises(Blocked): self.budget.reserve('2024-04-08',1)

    def test_invalid_settlement(self):
        attempt = self.budget.reserve('2024-04-08',1)
        with self.assertRaises(Blocked): self.budget.finish(attempt,'success',RESERVATION+1)
        self.assertEqual(self.budget.totals(),(1,RESERVATION))
        with self.assertRaises(Blocked): self.budget.reserve('2024-04-08',5)


if __name__ == '__main__': unittest.main()
