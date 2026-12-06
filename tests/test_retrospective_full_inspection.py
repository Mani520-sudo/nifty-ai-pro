from calendar import monthrange
from datetime import date,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import json,os,sqlite3,unittest
from unittest.mock import patch
from retrospective_full_inspection import (ENGINE,MANIFESTS,REPORTS,MONTHS,START,END,inspect_full_fixture,digest)
from retrospective_storage import MARKER


def enc(v): return json.dumps(v,separators=(',',':')).encode()


def build(base):
    def put(name,raw):
        p=base/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(raw); return p
    root=base/'store'; root.mkdir(mode=0o700)
    put('store/synthetic-fixture-marker',MARKER); put('store/lock',b''); put('.store.registration-id',b'1'*32)
    impl={name:digest(put('engine/'+name,name.encode()).read_bytes()) for name in ENGINE}
    pins={}
    for name in MANIFESTS:
        child='fee_reference.py' if 'phase2b' in name else 'MASTER.md'
        raw=b'generated reference'; put(str(Path('references')/Path(name).parent/child),raw)
        pins[name]=digest(put('references/'+name,(digest(raw)+'  '+child+'\n').encode()).read_bytes())
    for name in REPORTS: pins[name]=digest(put('references/'+name,name.encode()).read_bytes())
    put('references/PHASE_2C_FINAL_REVIEW.md',b'generated final review')
    jobs={}
    for y in range(2022,2027):
        for m in range(1,13):
            a=date(y,m,1); b=min(date(y,m,monthrange(y,m)[1]),END)
            for n in (1,5): jobs[f'upstox_{a}_{b}_{n}']=(y,m,n,f'https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/minutes/{n}/{b}/{a}')
    days=[START+timedelta(days=i) for i in range((END-START).days+1)]
    plan=dict(instrument='NSE_INDEX|Nifty 50',start=str(START),end=str(END),split_policy=dict(development_end='2024-12-31',inspected=['2022-01-03','2024-04-10'],embargo_sessions=[]),rights={'upstox':{'id':'upstox-private-v1'}},calendar=[dict(date=str(d),windows=[['09:15','09:20']] if d.day==2 else []) for d in days],routes=[v[3] for v in jobs.values()])
    reg=enc(dict(plan=plan,implementation=impl)); expected=digest(reg); put('store/sealed/registration.json',reg)
    with sqlite3.connect(root/'sealed/requests.sqlite') as db:
        db.executescript('CREATE TABLE registration(fingerprint TEXT PRIMARY KEY,ledger_id TEXT NOT NULL,evaluator_uid INTEGER NOT NULL); CREATE TABLE attempts(id INTEGER PRIMARY KEY,job TEXT NOT NULL,source TEXT NOT NULL,sent REAL NOT NULL,bytes INTEGER NOT NULL,state TEXT NOT NULL,status INTEGER,retry_at REAL NOT NULL DEFAULT 0,finished REAL,approval_sha256 TEXT); CREATE TABLE receipt_index(job TEXT PRIMARY KEY,digest TEXT NOT NULL); CREATE TABLE reviews(attempt_id INTEGER PRIMARY KEY REFERENCES attempts(id),approval_sha256 TEXT NOT NULL,reviewer TEXT NOT NULL,reviewed_utc TEXT NOT NULL);')
        db.execute('INSERT INTO registration VALUES(?,?,?)',(expected,'1'*32,os.geteuid()))
        for k,(y,m,n,url) in jobs.items():
            body=enc(dict(status='success',data=dict(candles=[[f'{y:04}-{m:02}-02T09:{15+i}:00+05:30',100,101,99,100,0,0] for i in range(0,5,n)])))
            receipt=enc(dict(job=k,url=url,source='upstox',plan=expected,rights='upstox-private-v1',sha256=digest(body),size=len(body),received_utc='2026-12-03T00:00:00+00:00'))
            if (y,m) in MONTHS:
                put('store/sealed/receipts/development/'+k+'.json',receipt); put('store/sealed/raw/development/upstox/'+digest(body),body)
            db.execute('INSERT INTO receipt_index VALUES(?,?)',(k,digest(receipt)))
            db.execute('INSERT INTO attempts(job,source,sent,bytes,state,status,finished,approval_sha256) VALUES(?,?,1,?,\'stored\',200,2,?)',(k,'upstox',len(body),'a'*64))
    db.close()
    return root,expected,pins


class FullTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory(); self.addCleanup(t.cleanup); self.base=Path(t.name); self.root,self.expected,self.pins=build(self.base)
    def run_full(self): return inspect_full_fixture(self.root,expected_registration_sha256=self.expected,reference_pins=self.pins)
    def change(self,sql):
        with sqlite3.connect(self.root/'sealed/requests.sqlite') as db: db.execute(sql)
        db.close()
    def test_complete_inventory(self):
        before={p:p.read_bytes() for p in self.base.rglob('*') if p.is_file()}
        out=self.run_full(); self.assertEqual((out['verified_receipts'],out['indexed_receipts'],out['complete_consistent_sessions'],out['full_scheduled_sessions'],out['excluded_sessions']),(68,120,34,36,2)); self.assertEqual((out['scheduled_1m'],out['full_scheduled_1m'],out['excluded_1m']),(170,180,10)); self.assertFalse(out['real_training_authorized']); self.assertEqual(before,{p:p.read_bytes() for p in self.base.rglob('*') if p.is_file()})
    def test_engine_and_manifest_child_before_parser(self):
        with patch('retrospective_full_inspection.inspect_fixture_month',side_effect=AssertionError('parsed')):
            p=self.base/'engine/requirements-warehouse.lock'; old=p.read_bytes(); p.write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError,'engine digest'): self.run_full()
            p.write_bytes(old); (self.base/'references/architecture/phase2b_reference/fee_reference.py').write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError,'manifest child'): self.run_full()
    def test_anchor(self):
        (self.base/'.store.registration-id').write_text('2'*32)
        with self.assertRaisesRegex(ValueError,'anchor mismatch'): self.run_full()
    def test_missing_inventory_even_protected_metadata(self):
        self.change("DELETE FROM receipt_index WHERE job LIKE 'upstox_2026-12-%'")
        with self.assertRaisesRegex(ValueError,'inventory mismatch'): self.run_full()
    def test_unexpected_attempt(self):
        self.change("UPDATE attempts SET state='interrupted',finished=NULL WHERE id=1")
        with self.assertRaisesRegex(ValueError,'attempt history'): self.run_full()
    def test_receipt_charge_preflight(self):
        self.change("UPDATE attempts SET bytes=bytes+1 WHERE job LIKE 'upstox_2024-12-%'")
        with patch('retrospective_full_inspection.inspect_fixture_month',side_effect=AssertionError('parsed')):
            with self.assertRaisesRegex(ValueError,'receipt charge mismatch'): self.run_full()
    def test_raw_tamper(self):
        for p in (self.root/'sealed/raw/development/upstox').iterdir(): p.write_bytes(p.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'raw payload mismatch'): self.run_full()
    def test_manifest_unsafe_path(self):
        name=MANIFESTS[0]; raw=('a'*64+'  ../outside\n').encode(); (self.base/'references'/name).write_bytes(raw); self.pins[name]=digest(raw)
        with self.assertRaisesRegex(ValueError,'unsafe manifest child'): self.run_full()

if __name__=='__main__': unittest.main()
