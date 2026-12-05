"""Synthetic audit regressions, with no broker or systemd session."""
import base64
from datetime import date, timedelta
import gzip
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from threading import Event
from unittest.mock import Mock, patch

from prospective import provider as p, recorder as r
from prospective.controls import digest
from prospective.store import Halt, Journal, SessionStop
from test_prospective_recorder import CAP, DAY, MS, frame, scope


class Controls(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.scope = scope()
        self.open, self.close, _ = r.sessions(self.scope)[0]
        self.store_id = self.scope['store_id']
        with Journal(self.root, CAP, store_id=self.store_id, provision=True):
            pass

    def journal(self, **kwargs):
        return Journal(self.root, CAP, store_id=self.store_id, **kwargs)

    def collect(self, rest, clock=None, stop=None, **kwargs):
        with patch.object(r, 'approval', return_value=self.close), patch.object(r, 'load', return_value={
                'rights_id': 'synthetic', 'code_sha256': 'synthetic'}):
            return r.collect(self.root, self.scope, self.open, self.close, DAY, stop or Event(),
                             rest=rest, clock=clock or (lambda: self.open), token_reader=lambda: 'fixture',
                             clock_check=kwargs.pop('clock_check', lambda: {'offset_ms':0,'uncertainty_ms':4}), **kwargs)

    def test_429_persists_across_restart(self):
        rest = Mock(side_effect=p.RateLimited('172800'))
        with self.assertRaises(SessionStop):
            self.collect(rest)
        with self.assertRaises(SessionStop):
            self.collect(rest)
        rest.assert_called_once()
        with self.journal() as j:
            self.assertGreater(float(dict(j.db.execute('SELECT * FROM stops'))['resume_after']),
                               (self.open+timedelta(days=1)).timestamp())

    def test_denial_requires_new_review(self):
        rest = Mock(side_effect=p.Denied('denied'))
        for _ in range(2):
            with self.assertRaisesRegex(Halt,'refused|denial'):
                self.collect(rest)
        rest.assert_called_once()

    def test_clock_and_revocation_block_requests(self):
        rest = Mock()
        with self.assertRaises(SessionStop):
            self.collect(rest, clock_check=lambda: {'offset_ms':190,'uncertainty_ms':20})
        with patch.object(Path,'exists',return_value=True), self.assertRaisesRegex(Halt,'revoked'):
            self.collect(rest)
        rest.assert_not_called()

    def test_expiry_during_rest_drops_response(self):
        clock = [self.open]
        def expire(*args):
            clock[0] = self.close
            return []
        with self.assertRaises(SessionStop):
            self.collect(expire, clock=lambda: clock[0])
        with self.journal() as j:
            self.assertEqual(j.db.execute('SELECT COUNT(*) FROM events').fetchone(), (0,))

    def test_next_session_after_transient_stop(self):
        tomorrow = '2000-01-04'
        self.scope['sessions'][tomorrow] = [t.replace(DAY,tomorrow) for t in self.scope['sessions'][DAY]]
        tick = [self.open]
        stop = Mock()
        stop.is_set.return_value = False
        def advance(seconds):
            tick[0] += timedelta(seconds=seconds)
        stop.wait.side_effect = advance
        capture = Mock(side_effect=[SessionStop('day exhausted'), None])
        r.scheduled(self.root,self.root,self.scope,stop,clock=lambda:tick[0],capture=capture)
        self.assertEqual([call.args[4] for call in capture.call_args_list], [DAY,tomorrow])

    def test_raw_roundtrip_and_snapshot_health(self):
        with self.journal() as j:
            cap = r.Capture(j,DAY,['NSE_FO|1'],1000)
            pkt = frame()
            self.assertFalse(cap.accept(pkt.SerializeToString(), MS))
            pkt.type = p.schema.initial_feed
            raw = pkt.SerializeToString()
            self.assertTrue(cap.accept(raw, MS))
            payload = json.loads(gzip.decompress(j.db.execute("SELECT payload FROM events WHERE kind='snapshot'").fetchone()[0]))
            self.assertEqual(base64.b64decode(payload['raw_base64']),raw)
            self.assertEqual(payload['raw_sha256'],r.sha256(raw).hexdigest())
            self.assertEqual(payload['observations'],p.decode(raw,cap.keys,MS,1000)[3])
            self.assertFalse(cap.accept(raw,MS+1))
            pkt.currentTs += 1
            self.assertFalse(cap.accept(pkt.SerializeToString(),MS+10000))
            cap.reset()
            pkt.type = p.schema.live_feed
            self.assertFalse(cap.accept(pkt.SerializeToString(),MS+2))
            cap.missing(MS+2000,MS)
            self.assertEqual(cap.reported, {'NSE_FO|1'})
            pkt.feeds['unexpected'].ltpc.ltp = 1
            self.assertFalse(cap.accept(pkt.SerializeToString(),MS+2))
            self.assertEqual(j.db.execute("SELECT COUNT(*) FROM events WHERE kind='gap'").fetchone(),(2,))

    def test_missing_and_replaced_store(self):
        path = self.root/'recorder.sqlite'
        backup = self.root/'backup'
        path.rename(backup)
        with self.assertRaisesRegex(Halt,'missing'):
            with self.journal():
                pass
        shutil.copyfile(backup,path)
        with self.assertRaisesRegex(Halt,'mismatch'):
            with self.journal():
                pass

    def test_missing_witness(self):
        (self.root/'budget.checkpoint').unlink()
        with self.assertRaisesRegex(Halt,'missing'):
            with self.journal():
                pass

    def test_full_cleanup_retains_budget_and_unreviewed_data(self):
        with self.journal() as j:
            j.register_retention(DAY,1)
            j.spend(DAY,'REST',1,1)
            j.write(DAY,'update',MS,{'sample':1})
            j.write('2000-01-01','update',MS,{'sample':2})
        filler = self.root/'fixture-fill'
        with filler.open('wb') as stream:
            stream.truncate(CAP)
        with self.journal(maintenance=True) as j:
            j.prune_reviewed(date.fromisoformat(DAY))
            self.assertEqual(j.db.execute('SELECT COUNT(*) FROM events').fetchone(),(2,))
            j.prune_reviewed(date(2000,1,4))
            self.assertEqual(j.db.execute('SELECT day FROM events').fetchall(),[('2000-01-01',)])
        filler.unlink()
        with self.journal() as j, self.assertRaisesRegex(Halt,'lifetime'):
            j.spend('2000-01-04','REST',1,1)

    def test_writer_contention_and_daily_limits(self):
        with self.journal() as j:
            with patch('prospective.store.time.sleep'), self.assertRaises(SessionStop):
                with self.journal(maintenance=True):
                    pass
            j.spend(DAY,'REST',1,3)
            with self.assertRaises(SessionStop):
                j.spend(DAY,'REST',1,3)
        with self.journal(maintenance=True) as j:
            j.spend('2000-01-04','REST',1,3)

    def test_review_lifetime_code_and_news(self):
        machine = '0123456789abcdef0123456789abcdef'
        machine_file = self.root/'synthetic-machine-id'
        machine_file.write_text(machine+'\n')

        def fixture_path(value, *args, **kwargs):
            if value == '/etc/machine-id':
                return machine_file
            return Path(value, *args, **kwargs)

        fixture = dict(scope_sha256=digest(self.scope), machine_sha256=r.sha256(
            machine.encode()).hexdigest(), incremental_inr=0,
            reviewer='synthetic', rights_evidence='synthetic', entitlement_evidence='synthetic',
            approved_at=self.open.isoformat(), expires_at=self.close.isoformat(), rights_id='fixture',
            raw_frames=True, code_sha256=r.code_digest(), **dict.fromkeys(r.PERMISSIONS,True))
        with patch.object(r,'load',return_value=fixture), patch.object(r,'Path',side_effect=fixture_path):
            self.assertEqual(r.approval(self.root,self.scope,self.open),self.close)
            for change in ({'expires_at':(self.open+timedelta(days=31)).isoformat()},
                           {'code_sha256':'stale'},{'raw_frames':False},
                           {'machine_sha256':'0'*64}):
                with self.subTest(change=change), patch.dict(fixture,change), self.assertRaises(Halt):
                    r.approval(self.root,self.scope,self.open)
            machine_file.write_text('\n')
            with self.assertRaises(Halt):
                r.approval(self.root,self.scope,self.open)
            machine_file.unlink()
            with self.assertRaises(FileNotFoundError):
                r.approval(self.root,self.scope,self.open)
            machine_file.write_text(machine+'\n')
            self.assertEqual(r.approval(self.root,self.scope,self.open),self.close)
            self.scope['news'] = {}
            with patch.dict(fixture,{'scope_sha256':digest(self.scope)}), self.assertRaises(Halt):
                r.approval(self.root,self.scope,self.open)

    def test_futures_mismatch_and_missing_master(self):
        rows = self.scope['masters'][DAY]['contracts']
        with self.assertRaises(Halt):
            r.verify_contracts(rows, [dict(rows[-1],expiry='2000-01-29')], futures=True)
        self.scope['masters'].clear()
        with self.assertRaises(SessionStop):
            r.contract_master(self.scope,DAY)

    def test_staged_proposal_binds_sources_and_rules(self):
        from prospective.stage import proposal
        s = self.scope
        s['selection'] = dict(master_source='fixture-master', calendar_source='fixture-calendar',
                              min_strike=90, max_strike=110, counts={'CE':1,'PE':1,'FUT':1})
        master = dict(s['masters'][DAY], source='fixture-master', day=DAY)
        calendar = dict(source='fixture-calendar',sessions=s['sessions'])
        result = proposal(s,DAY,calendar,master)
        self.assertEqual(result['masters'][DAY]['source_master_sha256'],digest(master))
        with self.assertRaisesRegex(Halt,'unexpected'):
            proposal(s,DAY,dict(calendar,source='unknown'),master)
        s['selection']['min_strike'] = 101
        with self.assertRaisesRegex(Halt,'incomplete'):
            proposal(s,DAY,calendar,master)

    def test_unit_identity_restart_and_shutdown_contract(self):
        from configparser import ConfigParser
        folder = Path(r.__file__).parent
        for suffix in ('', '-prune','-provision'):
            unit = ConfigParser(strict=False, interpolation=None)
            unit.read(folder / ('nifty-prospective'+suffix+'.service'))
            service = unit['Service']
            self.assertEqual(service.get('User','nifty-prospective'),'nifty-prospective')
            self.assertEqual(service['DynamicUser'],'yes')
            self.assertEqual(service['StateDirectoryMode'],'0700')
            self.assertEqual(service.get('Restart','no'),'no')
        timer = (folder/'nifty-prospective-prune.timer').read_text()
        self.assertIn('Persistent=true',timer)
        self.assertIn('OnUnitInactiveSec=15min',timer)

    def test_news_identity_first_receipt_and_unknown_revision(self):
        item = {'article_link':'https://allowed.invalid/a?tracking=1', 'published_time':self.open.isoformat(),
                'summary':'omit', 'entities':['synthetic']}
        news = dict(rights_evidence='fixture', publisher_hosts=['allowed.invalid'], licensed_fields=['entities'])
        with self.journal() as j:
            for elapsed in (1,1000):
                r.record_news(j,DAY,[item],r.epoch(self.open)+elapsed,news)
            rows = j.db.execute("SELECT received,payload FROM events WHERE kind='news_metadata'").fetchall()
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0][0],r.epoch(self.open)+1)
            data = json.loads(gzip.decompress(rows[0][1]))
            self.assertEqual(data['url'],'https://allowed.invalid/a')
            self.assertIsNone(data['revision'])
            self.assertEqual(data['entities'],['synthetic'])
            self.assertNotIn('summary',data)

    def test_custody_rejects_readable_credential_and_symlink(self):
        import os
        for name in ('approval.json','scope.json','upstox_token'):
            path = self.root/name
            path.touch(mode=0o600)
        r.verify_custody(self.root, os.getuid())
        token = self.root/'upstox_token'
        token.chmod(0o644)
        with self.assertRaises(Halt):
            r.verify_custody(self.root, os.getuid())
        token.unlink()
        token.symlink_to(self.root/'scope.json')
        with self.assertRaises(Halt):
            r.verify_custody(self.root, os.getuid())
