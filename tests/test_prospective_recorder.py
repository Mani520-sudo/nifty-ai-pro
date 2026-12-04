"""Offline recorder fault injection. All prices, keys and dates are fixtures."""
import base64
from datetime import datetime, timedelta, timezone
import gzip
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

from prospective import provider as p, recorder as r
from prospective.store import Halt, Journal, private_directory

DAY = '2000-01-03'
MS = 946866600000
CAP = 16 * 1024 ** 2


def frame():
    packet = p.schema.FeedResponse(type=p.schema.live_feed, currentTs=MS)
    book = packet.feeds['NSE_FO|1'].fullFeed.marketFF
    book.marketLevel.bidAskQuote.add(bidP=24, askP=25, bidQ=10, askQ=5)
    book.ltpc.ltp = 24.5
    book.ltpc.ltt = MS - 50
    book.vtt = 100
    book.optionGreeks.delta = 0.5
    return packet


def scope():
    contracts = [dict(instrument_key=f'NSE_FO|{n}', instrument_type=kind, underlying_key=p.INDEX,
                      expiry='2000-01-27', strike_price=100, segment='NSE_FO', lot_size=25)
                 for n, kind in enumerate(('CE', 'PE', 'FUT'), 1)]
    return dict(masters={DAY: dict(source='synthetic fixture', as_of='2000-01-03T08:00:00+05:30', contracts=contracts)},
                sessions={DAY: ['2000-01-03T09:15:00+05:30', '2000-01-03T15:30:00+05:30']},
                calendar_evidence='synthetic calendar', max_subscriptions=5, max_connections=2,
                max_rest_requests=8, clock_tolerance_ms=200,
                store_id='fb4ffaf1-bf3c-445d-98ad-1d789235d422', lifetime_limits={'REST': 12, 'connection': 4}, retention_days=1, stale_ms=1000, max_disk_bytes=CAP,
                feed_host='fixture.upstox.com')


class RecorderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_book_and_missing_fields(self):
        packet = frame()
        row, = p.decode(packet.SerializeToString(), {'NSE_FO|1'}, MS, 1000)[3]
        self.assertEqual(row['quality'], 'fresh_envelope')
        self.assertEqual(row['data']['best']['bidQ'], 10)
        self.assertEqual(row['data']['greeks'], {'delta': 0.5})
        self.assertNotIn('oi', row['data'])
        self.assertEqual(row['data']['ltt'], MS - 50)
        self.assertIsNone(row['quote_timestamp'])
        packet.feeds['NSE_FO|1'].fullFeed.marketFF.marketLevel.Clear()
        self.assertEqual(p.decode(packet.SerializeToString(), {'NSE_FO|1'}, MS, 1000)[3][0]['quality'],
                         'missing_or_invalid_book')

    def test_staleness(self):
        row, = p.decode(frame().SerializeToString(), {'NSE_FO|1'}, MS + 5000, 1000)[3]
        self.assertEqual(row['quality'], 'timestamp_outside_tolerance')

    def test_replay_malformed_duplicate(self):
        source = self.root / 'fixture'
        raw = frame().SerializeToString()
        source.write_text(''.join(json.dumps(dict(received_ms=MS+i,
                              protobuf_base64=base64.b64encode(data).decode()))+'\n'
                                  for i, data in enumerate((raw, b'bad', raw))))
        self.assertEqual(r.replay(self.root, source), {'gap': 1, 'update': 1})

    def test_restart_and_atomic_checkpoint(self):
        pkt = frame()
        pkt.type = p.schema.initial_feed
        with Journal(self.root, CAP) as j:
            self.assertTrue(r.Capture(j, DAY, ['NSE_FO|1'], 1000).accept(pkt.SerializeToString(), MS))
            j.spend(DAY, 'REST', 1)
        child = "import sqlite3,os,sys; db=sqlite3.connect(sys.argv[1]); db.execute('DELETE FROM events'); os._exit(17)"
        self.assertEqual(subprocess.run([sys.executable, '-c', child, self.root/'recorder.sqlite']).returncode, 17)
        with Journal(self.root, CAP) as j:
            self.assertEqual(j.latest(DAY), MS)
            self.assertFalse(r.Capture(j, DAY, ['NSE_FO|1'], 1000).accept(pkt.SerializeToString(), MS+1))
            with self.assertRaises(Halt):
                j.spend(DAY, 'REST', 1)
            self.assertEqual(j.db.execute('PRAGMA integrity_check').fetchone(), ('ok',))

    def test_disk_limit(self):
        with Journal(self.root, CAP) as j:
            with (self.root/'occupied').open('wb') as f:
                f.truncate(CAP)
            with self.assertRaisesRegex(Halt, 'storage budget'):
                j.write(DAY, 'update', MS, {'synthetic': 1})

    def test_transport_scope_and_redaction(self):
        for url in ('ws://fixture.upstox.com/a?q=1', 'wss://elsewhere.example/a?q=1'):
            with self.assertRaises(p.ProviderError):
                p.websocket_url(url, 'fixture.upstox.com')
        with patch.object(p, 'build_opener', side_effect=ValueError('fixture-secret')):
            with self.assertRaises(p.ProviderError) as failure:
                p.read_rest('fixture-secret', p.AUTHORIZE)
            self.assertNotIn('fixture-secret', str(failure.exception))
        with self.assertRaises(p.ProviderError):
            p.read_rest('fixture-secret', '/orders')

    def test_review_and_calendar(self):
        s = scope()
        opening, closing, day = r.sessions(s)[0]
        self.assertEqual(day, DAY)
        with self.assertRaises(FileNotFoundError):
            r.collect(self.root, s, opening, closing, day, Mock(), clock=lambda: opening)
        s['masters'][day]['contracts'][0]['expiry'] = '1999-12-01'
        with self.assertRaises(Halt):
            r.contract_master(s, day)

    def test_disconnect_reconnect_news_then_stop(self):
        s = scope()
        s['news'] = dict(category='instrument_keys', rights_evidence='synthetic fixture',
                         start_by_day={DAY: DAY+'T08:00:00+05:30'}, interval_minutes=60,
                         publisher_hosts=['example.invalid'])
        opening, closing, day = r.sessions(s)[0]
        now = [opening - timedelta(minutes=75)]
        stop = Mock()
        stop.is_set.return_value = False
        def advance(seconds):
            now[0] += timedelta(seconds=seconds)
        stop.wait.side_effect = advance
        socket = MagicMock()
        def receive(timeout):
            stop.is_set.return_value = True
            return frame().SerializeToString()
        socket.__enter__.return_value.recv.side_effect = receive
        dial = Mock(side_effect=[OSError('fixture-secret'), socket])
        authorization = {'authorized_redirect_uri': 'wss://fixture.upstox.com/path?fixture=yes'}
        rest = Mock(side_effect=[[dict(published_time=DAY+'T07:15:00+05:30',
                                       article_link='https://example.invalid/item', summary='omit')],
                                 s['masters'][day]['contracts'], s['masters'][day]['contracts'],
                                 authorization, authorization])
        with Journal(self.root, CAP, store_id=s['store_id'], provision=True):
            pass
        with patch.object(r, 'approval', return_value=closing), patch.object(r, 'load', return_value={
                'rights_id': 'synthetic', 'code_sha256':'synthetic'}), self.assertRaises(r.SessionStop):
            r.collect(self.root, s, opening, closing, day, stop, clock=lambda: now[0],
                      rest=rest, dial=dial, clock_check=lambda: {'offset_ms': 0, 'uncertainty_ms': 1},
                      token_reader=lambda: 'fixture-secret')
        self.assertEqual(dial.call_count, 2)
        with Journal(self.root, CAP) as j:
            events = dict(j.db.execute('SELECT kind,payload FROM events'))
            gaps = [gzip.decompress(row[0]).decode() for row in j.db.execute("SELECT payload FROM events WHERE kind='gap'")]
            self.assertTrue(any('transport_interrupted' in gap for gap in gaps))
            self.assertNotIn('fixture-secret', gzip.decompress(events['gap']).decode())
            news = json.loads(gzip.decompress(events['news_metadata']))
            self.assertEqual(news['url'], 'https://example.invalid/item')
            self.assertNotIn('summary', news)
            self.assertEqual(j.db.execute("SELECT count FROM budgets WHERE kind='REST'").fetchone(), (5,))

    def test_master_conflict_and_purge(self):
        with Journal(self.root, CAP) as j:
            j.write(DAY, 'master', MS, {'key': 1})
            with self.assertRaises(Halt):
                j.write(DAY, 'master', MS, {'key': 2})
            j.register_retention(DAY, 1)
            j.prune_reviewed(r.date(2000,1,4))
            self.assertEqual(j.db.execute('SELECT COUNT(*) FROM events').fetchone(), (0,))
