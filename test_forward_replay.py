from contextlib import closing
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from forward_budget import Blocked, ForwardBudget, RESERVATION, initialize_fixture
from forward_replay import WitnessedBudget, initialize_witness, replay

EVIDENCE = 'b' * 64


class ReplayTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'usage.sqlite'
        self.witness = Path(temp.name)/'checkpoint'
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""CREATE TABLE fixture_identity(purpose TEXT);
            INSERT INTO fixture_identity VALUES ('synthetic-only');
            CREATE TABLE reservations(id INTEGER PRIMARY KEY, settled INTEGER);
            CREATE TABLE holds(source TEXT);
            CREATE TABLE cooldowns(source TEXT);""")
        initialize_fixture(self.path,EVIDENCE)
        self.budget = ForwardBudget(self.path,EVIDENCE)
        initialize_witness(self.witness,self.path)
        self.checked = WitnessedBudget(self.budget,self.witness)

    def test_restore_old_database(self):
        old = self.path.read_bytes()
        ident = self.checked.reserve('2024-04-08',1)
        self.checked.finish(ident,'success',17)
        self.path.write_bytes(old)
        with self.assertRaises(Blocked): self.checked.totals()

    def test_missing_witness(self):
        self.witness.unlink()
        with self.assertRaises(Blocked): self.checked.reserve('2024-04-08',1)
        self.assertFalse(self.witness.exists())

    def test_direct_unwitnessed_commit(self):
        self.budget.reserve('2024-04-08',1)
        with self.assertRaises(Blocked): self.checked.totals()

    def test_concurrent(self):
        def attempt(_):
            try: return self.checked.reserve('2024-04-08',1)
            except Blocked: return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            ids = list(pool.map(attempt,range(8)))
        self.assertEqual(sum(x is not None for x in ids),1)
        self.assertEqual(self.checked.totals(),(1,RESERVATION))

    def test_witness_cannot_initialize_twice(self):
        with self.assertRaises(FileExistsError): initialize_witness(self.witness,self.path)

    def test_incomplete_witness(self):
        self.witness.write_bytes(self.witness.read_bytes()[:-1])
        with self.assertRaises(Blocked): self.checked.totals()

    def test_real_fetch_protocol_fixture(self):
        from acquisition_adapters import make_job
        job = make_job({'dataset':'india_vix','day':'2024-04-08','minutes':1})
        self.assertEqual(replay(job,self.checked),'stored')
        count, used = self.checked.totals()
        self.assertEqual(count,1)
        self.assertGreater(used,0)
        with self.assertRaises(Blocked): replay(job,self.checked)
        self.assertEqual(self.checked.totals(),(count,used))

    def test_real_fetch_denial_fixture(self):
        from acquisition_adapters import make_job
        from pilot_budget import Stop
        job = make_job({'dataset':'india_vix','day':'2024-04-08','minutes':5})
        with self.assertRaises(Stop): replay(job,self.checked,code=403)
        self.assertEqual(self.checked.totals(),(1,0))
        with self.assertRaises(Blocked): self.checked.reserve('2024-04-12',5)

    def test_real_fetch_retry_fixture(self):
        from acquisition_adapters import make_job
        job = make_job({'dataset':'india_vix','day':'2024-04-08','minutes':5})
        with self.assertRaises(Blocked): replay(job,self.checked,code=429)
        self.assertEqual(self.checked.totals()[0],1)
        with self.assertRaises(Blocked): self.checked.reserve('2024-04-12',1)


if __name__ == '__main__': unittest.main()
