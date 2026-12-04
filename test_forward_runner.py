import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from forward_budget import Blocked, initialize_fixture, ForwardBudget
from forward_replay import initialize_witness, WitnessedBudget
from forward_runner import forward_plan, fixture_collect, production_collect
from acquisition import source_scopes
from pilot_budget import Stop, digest, encoded
from warehouse_plan import calendar_day
from warehouse_store import grid

EVIDENCE = 'c' * 64


class CandidateIntegrationTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        base = Path(t.name)
        self.root = base/'store'
        self.account = base/'account'
        self.root.mkdir(mode=0o700)
        self.account.mkdir(mode=0o700)
        self.db = self.account/'usage.sqlite'
        with closing(sqlite3.connect(self.db)) as db, db:
            db.executescript("""CREATE TABLE fixture_identity(purpose TEXT);
            INSERT INTO fixture_identity VALUES ('synthetic-only');
            CREATE TABLE reservations(id INTEGER PRIMARY KEY, settled INTEGER);
            CREATE TABLE holds(source TEXT);
            CREATE TABLE cooldowns(source TEXT);""")
        initialize_fixture(self.db,EVIDENCE)
        witness = base/'checkpoint'
        initialize_witness(witness,self.db)
        self.budget = WitnessedBudget(ForwardBudget(self.db,EVIDENCE),witness)
        self.plan,self.jobs = forward_plan(self.root,self.account)
        now = datetime.now(timezone.utc)
        self.approval = dict(plan_sha256=digest(encoded(self.plan)),
            independent_review_approved=True, incremental_inr=0,
            calendar_and_exceptions_reviewed=True, local_only=True,
            reviewer='SYNTHETIC FIXTURE ONLY',
            issued_utc=(now-timedelta(minutes=1)).isoformat(),
            expires_utc=(now+timedelta(minutes=10)).isoformat(),
            permissions={'upstox':dict(bulk_local_use=True,evidence='fixture only',
            rights_id='fixture-only',scope_sha256=source_scopes(self.jobs)['upstox'],
            entitlement=True,retention=True,personal_research=True,coverage=True,
            timestamp_semantics=True)})

    def body(self, job):
        stamps = sorted(grid(job.day,calendar_day(job.day)['windows'],job.minutes))
        return json.dumps({'status':'success','data':{'candles':[
            [s.isoformat(),12,13,11,12,0,0] for s in stamps]}}).encode()

    def collect(self,responses):
        return fixture_collect(self.root,self.account,self.budget,self.approval,responses)

    def test_complete_eight_jobs_and_cache(self):
        responses = {job.key:(200,self.body(job)) for job in self.jobs}
        result = self.collect(responses)
        self.assertEqual(len(result),8)
        self.assertTrue(all(x['quality']=='candidate' and x['research_admission']=='BLOCKED' for x in result))
        self.assertEqual(self.budget.totals(),(8,sum(len(b) for _,b in responses.values())))
        self.assertEqual(len(list(self.root.glob('candidate-v3/**/*.parquet'))),8)
        self.assertTrue(all(x['transport']=='cached' for x in self.collect(responses)))
        self.assertEqual(self.budget.totals()[0],8)

    def test_incomplete_session_stops(self):
        job = self.jobs[0]
        body = b'{"status":"success","data":{"candles":[]}}'
        with self.assertRaises(Blocked):
            self.collect({job.key:(200,body)})
        self.assertEqual(self.budget.totals(),(1,len(body)))
        self.assertFalse(list(self.root.glob('candidate-v3/**/*.parquet')))
        with self.assertRaises(Blocked):
            self.collect({self.jobs[1].key:(200,self.body(self.jobs[1]))})

    def test_denial_stops(self):
        with self.assertRaises(Blocked):
            self.collect({self.jobs[0].key:(403,b'')})
        self.assertEqual(self.budget.totals(),(1,0))
        with self.assertRaisesRegex(Stop, 'upstox suspended by attempt 1'):
            self.collect({self.jobs[1].key:(200,self.body(self.jobs[1]))})
        self.assertEqual(self.budget.totals(),(1,0))
        with closing(sqlite3.connect(self.root/'pilot.sqlite')) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM attempts').fetchone(), (1,))
        self.assertFalse(list(self.root.glob('candidate-v3/**/*.parquet')))

    def test_invalid_approval_no_reservation(self):
        self.approval['independent_review_approved'] = False
        with self.assertRaises(Stop):
            self.collect({self.jobs[0].key:(200,self.body(self.jobs[0]))})
        self.assertEqual(self.budget.totals(),(0,0))
        self.assertFalse((self.root/'pilot.sqlite').exists())

    def test_wrong_scope_no_reservation(self):
        self.approval['permissions']['upstox']['scope_sha256'] = '0'*64
        with self.assertRaises(Stop):
            self.collect({self.jobs[0].key:(200,self.body(self.jobs[0]))})
        self.assertEqual(self.budget.totals(),(0,0))

    def test_production_disabled(self):
        with self.assertRaises(Blocked): production_collect()


if __name__ == '__main__': unittest.main()
