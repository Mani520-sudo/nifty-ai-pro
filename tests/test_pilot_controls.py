"""Synthetic transport, tokens and receipts for offline Phase 2C control tests.

Only standard-library code paths are exercised here: egress allowlist, shared ledger,
streaming cap, stop rules, token handling and receipt provenance. No network, no market data.
"""
import ast
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from urllib.request import Request

import coverage_pilot as pilot
import pilot_budget as transport
from pilot_budget import Budget, Stop, exclusive

TOKEN = 'synthetic-token-not-a-credential'
DAY = '2022-01-03'


class Body(BytesIO):
    def __init__(self, data, code=200, headers=None):
        super().__init__(data)
        self.code = code
        self.headers = headers or {}

    def getcode(self):
        return self.code


class Greedy(Body):
    """Misbehaving stream that ignores the requested size."""
    def read(self, size=-1):
        return super().read(-1)


class Stalls(Body):
    def read(self, size=-1):
        raise TimeoutError('synthetic stall')


def candle_request(day=DAY, minutes=1):
    return pilot.request(pilot.task(day, minutes)[1], TOKEN)


def reference_request(day=DAY):
    return pilot.request(pilot.task(day, None)[1], None)


def success():
    return json.dumps({'status': 'success', 'data': {'candles': []}}).encode()


class ControlTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.budget = Budget(self.root, pilot.plan())

    def stored_bytes(self):
        return b''.join(p.read_bytes() for p in self.root.rglob('*') if p.is_file())

    def test_registered_scope_caps_and_user_agent(self):
        self.assertEqual(list(pilot.SESSIONS), ['2022-01-03', '2025-12-30', '2026-01-06', '2026-12-02'])
        self.assertEqual(pilot.INSTRUMENT, 'NSE_INDEX|Nifty 50')
        self.assertEqual((transport.ATTEMPTS, transport.BYTE_LIMIT, transport.CANDLE_LIMIT),
                         (30, 20 * 1024**2, 8))
        for day, minutes in (('2024-04-10', 1), ('2022-01-04', 1), (DAY, 3), (DAY, 0), (DAY, 15)):
            with self.subTest(day=day, minutes=minutes), self.assertRaisesRegex(Stop, 'registered scope'):
                pilot.task(day, minutes)
        with self.assertRaisesRegex(Stop, 'Analytics Token is required'):
            pilot.request(pilot.task(DAY, 1)[1], None)
        self.assertEqual(candle_request().get_header('User-agent'), 'NIFTY-AI-PRO/1.1')
        self.assertFalse(reference_request().has_header('Authorization'))

    def test_egress_allowlist_refuses_before_any_attempt(self):
        bearer = {'Authorization': 'Bearer ' + TOKEN}
        up, ref = candle_request().full_url, reference_request().full_url
        refused = [
            (Request('https://api.upstox.com/v2/order/place', data=b'{}', headers=bearer), 'upstox'),
            (Request('https://api.upstox.com/v2/expired-instruments/historical-candle/'
                     'NSE_FO%7C54452%7C24-04-2025/1minute/2025-01-02/2025-01-02', headers=bearer), 'upstox'),
            (Request(up.replace('https:', 'http:'), headers=bearer), 'upstox'),
            (Request(up.replace('/minutes/1/', '/minutes/2/'), headers=bearer), 'upstox'),
            (Request(up.replace('Nifty%2050', 'Nifty%20Bank'), headers=bearer), 'upstox'),
            (Request(up.replace('2022-01-03/2022-01-03', '2022-01-04/2022-01-04'), headers=bearer), 'upstox'),
            (Request(up.replace('/2022-01-03/2022-01-03', '/2022-01-03/2021-12-01'), headers=bearer), 'upstox'),
            (Request(up), 'upstox'),
            (Request(ref, headers=bearer), 'nse'),
            (Request(ref, data=b'x'), 'nse'),
            (Request(ref.replace('03012022', '04012022')), 'nse'),
            (Request(ref.replace('ind_close_all', 'ind_close_all_x')), 'nse'),
            (reference_request(), 'upstox'),
            (candle_request(), 'nse'),
            (reference_request(), 'groww'),
        ]
        opener = Mock()
        for req, source in refused:
            with self.subTest(url=req.full_url, source=source):
                with self.assertRaisesRegex(Stop, 'allowlist'):
                    self.budget.fetch(req, 'key', source, opener)
        # Connection target altered after construction while full_url stays approved.
        for make, source in ((candle_request, 'upstox'), (reference_request, 'nse')):
            proxied, rewritten = make(), make()
            proxied.set_proxy('proxy.invalid:8080', 'http')
            rewritten.host = 'other.invalid'
            for req in (proxied, rewritten):
                with self.subTest(source=source, host=req.host), self.assertRaisesRegex(Stop, 'allowlist'):
                    self.budget.fetch(req, 'key', source, opener)
        opener.open.assert_not_called()
        self.assertEqual(self.budget.totals()['attempts'], 0)
        self.assertNotIn(TOKEN.encode(), self.stored_bytes())
        for day in pilot.SESSIONS:
            for minutes in (None, 1, 5):
                _, sample = pilot.task(day, minutes)
                transport.approved(pilot.request(sample, TOKEN), sample.provider)

    def test_header_method_body_and_selector_isolation(self):
        rejected = []
        for make, source in ((reference_request, 'nse'), (candle_request, 'upstox')):
            for name in ('Cookie', 'Proxy-Authorization', 'Host', 'authorization', 'X-Api-Key'):
                req = make()
                req.headers[name] = TOKEN
                rejected.append((req, source))
            req = make()
            req.add_unredirected_header('Authorization', 'Bearer ' + TOKEN)
            rejected.append((req, source))
            req = make()
            req.method = 'HEAD'
            rejected.append((req, source))
            req = make()
            req.method = 'GET'
            req.data = b'x'
            rejected.append((req, source))
            req = make()
            req.selector = '/unapproved'
            rejected.append((req, source))
        req = candle_request()
        req.headers['Authorization'] = 'Bearer invalid token'
        rejected.append((req, 'upstox'))
        opener = Mock()
        for req, source in rejected:
            with self.subTest(source=source, method=req.get_method()), self.assertRaisesRegex(Stop, 'allowlist'):
                self.budget.fetch(req, 'key', source, opener)
        opener.open.assert_not_called()
        self.assertEqual(self.budget.totals()['attempts'], 0)

    def test_retry_uses_fresh_canonical_request(self):
        original = candle_request()
        seen = []
        def dispatch(req, timeout):
            self.assertEqual(req.headers, original.headers)
            self.assertFalse(req.unredirected_hdrs)
            seen.append(req)
            req.add_unredirected_header('Host', 'api.upstox.com')
            return Body(b'busy', 503) if len(seen) == 1 else Body(success())
        opener = Mock()
        opener.open.side_effect = dispatch
        self.assertEqual(self.budget.fetch(original, 'retry', 'upstox', opener, sleep=Mock()), success())
        self.assertEqual(len(seen), 2)
        self.assertIsNot(seen[0], seen[1])
        self.assertFalse(original.unredirected_hdrs)

    def test_upstox_auth_payment_redirect_and_client_errors_stop_once(self):
        never = Mock(side_effect=AssertionError('auth and payment errors are never retried'))
        for status in (400, 401, 402, 403, 302):
            with self.subTest(status=status):
                opener = Mock()
                opener.open.side_effect = HTTPError(candle_request().full_url, status, 'ignored', {},
                                                    BytesIO(TOKEN.encode()))
                with self.assertRaisesRegex(Stop, f'^HTTP {status}$'):
                    self.budget.fetch(candle_request(), f'upstox-{status}', 'upstox', opener, sleep=never)
                self.assertEqual(opener.open.call_count, 1)
        self.assertEqual(self.budget.totals()['attempts'], 5)
        self.assertEqual(self.budget.totals()['candle_slots'], 0)
        self.assertEqual(self.budget.totals()['bytes_charged'], 5 * len(TOKEN))
        self.assertFalse((self.root / 'upstox').exists())
        self.assertNotIn(TOKEN.encode(), self.stored_bytes())

    def test_retry_exhaustion_and_retry_after_rules(self):
        sleep = Mock()
        opener = Mock()
        opener.open.side_effect = [Body(b'busy', 503) for _ in range(3)]
        with self.assertRaisesRegex(Stop, '^HTTP 503$'):
            self.budget.fetch(candle_request(), 'retry', 'upstox', opener, sleep=sleep)
        self.assertEqual(opener.open.call_count, 3)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [1, 2])
        self.assertEqual((self.budget.totals()['candle_slots'], self.budget.totals()['bytes_charged']), (0, 12))
        for header, message in (('61', 'defer'), ('soon', 'unrecognized'),
                                ('Wed, 21 Oct 2015 07:28:00', 'unrecognized')):
            with self.subTest(retry_after=header):
                opener = Mock()
                opener.open.return_value = Body(b'', 429, {'Retry-After': header})
                with self.assertRaisesRegex(Stop, message):
                    self.budget.fetch(candle_request(minutes=5), 'retry-' + header, 'upstox', opener, sleep=sleep)
                self.assertEqual(opener.open.call_count, 1)
        sleep.reset_mock()
        opener = Mock()
        opener.open.side_effect = [Body(b'', 429, {'Retry-After': '2'}), Body(success())]
        self.assertEqual(self.budget.fetch(candle_request(minutes=5), 'retry-ok', 'upstox', opener, sleep=sleep),
                         success())
        sleep.assert_called_once_with(2)
        self.assertEqual(self.budget.totals()['attempts'], 8)
        self.assertEqual(self.budget.totals()['candle_slots'], 1)

    def test_uncertain_outcomes_keep_their_slot_and_block_blind_retry(self):
        opener = Mock()
        opener.open.side_effect = URLError('synthetic outage')
        with self.assertRaisesRegex(Stop, 'transport failure'):
            self.budget.fetch(candle_request(), 'upstox-a', 'upstox', opener)
        with self.assertRaisesRegex(Stop, 'uncertain'):
            self.budget.fetch(candle_request(), 'upstox-a', 'upstox', opener)
        self.assertEqual(opener.open.call_count, 1)
        opener = Mock()
        opener.open.return_value = Stalls(b'')
        with self.assertRaisesRegex(Stop, 'transport failure'):
            self.budget.fetch(candle_request(minutes=5), 'upstox-b', 'upstox', opener)
        # The pre-charged chunk is never refunded after an interrupted read.
        self.assertEqual(self.budget.totals()['bytes_charged'], transport.CHUNK)
        opener = Mock()
        opener.open.return_value = Body(json.dumps({'status': 'error'}).encode())
        with self.assertRaisesRegex(Stop, 'confirm success'):
            self.budget.fetch(candle_request(minutes=5), 'upstox-c', 'upstox', opener)
        with self.assertRaisesRegex(Stop, 'already received'):
            self.budget.fetch(candle_request(minutes=5), 'upstox-c', 'upstox', opener)
        self.assertEqual(opener.open.call_count, 1)
        self.assertEqual(self.budget.totals()['candle_slots'], 3)
        self.assertFalse((self.root / 'upstox').exists())

    def test_credential_echo_is_never_stored(self):
        opener = Mock()
        opener.open.return_value = Body(json.dumps({'status': 'success', 'echo': TOKEN}).encode())
        with self.assertRaisesRegex(Stop, 'credential'):
            self.budget.fetch(candle_request(), 'echo', 'upstox', opener)
        self.assertFalse((self.root / 'upstox').exists())
        self.assertNotIn(TOKEN.encode(), self.stored_bytes())

    def test_stream_overread_truncation_and_length_header(self):
        opener = Mock()
        with patch.object(transport, 'BYTE_LIMIT', 10), patch.object(transport, 'CHUNK', 4):
            opener.open.return_value = Greedy(b'x' * 50)
            with self.assertRaisesRegex(Stop, 'more than the requested'):
                self.budget.fetch(reference_request(), 'greedy', 'nse', opener)
            # Bytes actually delivered are charged, and the exhausted allowance stops the next request.
            self.assertEqual(self.budget.totals()['bytes_charged'], 50)
            with self.assertRaisesRegex(Stop, 'allowance exhausted'):
                self.budget.fetch(reference_request(), 'after', 'nse', opener)
        self.assertEqual(opener.open.call_count, 1)
        for length, message in (('10', 'truncated'), ('+3', 'invalid response length'),
                                ('\u0663', 'invalid response length'), ('', 'invalid response length')):
            with self.subTest(length=length):
                opener.open.return_value = Body(b'abc', headers={'Content-Length': length})
                with self.assertRaisesRegex(Stop, message):
                    self.budget.fetch(reference_request(), 'length-' + length, 'nse', opener)
        self.assertFalse((self.root / 'nse').exists())

    def test_ledger_loss_preregistration_change_and_concurrent_run(self):
        (self.root / 'ledger.json').unlink()
        with self.assertRaisesRegex(Stop, 'ledger is missing'):
            Budget(self.root, pilot.plan())
        other = TemporaryDirectory()
        self.addCleanup(other.cleanup)
        fresh = Path(other.name)
        Budget(fresh, pilot.plan())
        changed = dict(pilot.plan(), caps=dict(attempts=31, response_body_bytes=transport.BYTE_LIMIT,
                                               candle_responses=transport.CANDLE_LIMIT))
        with self.assertRaisesRegex(Stop, 'preregistration mismatch'):
            Budget(fresh, changed)
        with exclusive(fresh):
            with self.assertRaisesRegex(Stop, 'another local pilot'):
                with exclusive(fresh):
                    pass

    def test_receipt_identity_must_match_the_registered_request(self):
        key = 'upstox-2022-01-03-1'
        event = dict(key=key, source='upstox', url=candle_request(minutes=5).full_url, result='stored',
                     sha256='0' * 64, slot=True, bytes=1)
        with self.assertRaisesRegex(Stop, 'mismatch'):
            pilot.record(self.root, self.root / 'prior', [event], DAY, 1)
        stored = [dict(event, url=candle_request().full_url, sha256=c * 64) for c in 'ab']
        with self.assertRaisesRegex(Stop, 'ambiguous'):
            pilot.record(self.root, self.root / 'prior', stored, DAY, 1)
        with self.assertRaisesRegex(Stop, 'invalid receipt checksum'):
            pilot.record(self.root, self.root / 'prior', [dict(stored[0], sha256='A' * 64)], DAY, 1)

    def test_prior_nse_reference_requires_matching_receipt_and_bytes(self):
        day = '2025-12-30'
        raw = b'synthetic NSE daily bytes'
        checksum = transport.digest(raw)
        receipt_id = 'f' * 32
        url = reference_request(day).full_url
        good = dict(id=receipt_id, status='stored', source=url, sha256=checksum,
                    time_utc='2026-12-01T00:00:00+00:00',
                    request=dict(provider='nse', instrument='indices', day=day, minutes=None, segment=None))
        prior = self.root / 'prior'
        (prior / 'manifests').mkdir(parents=True)
        (prior / 'objects').mkdir()
        (prior / 'objects' / checksum).write_bytes(raw)
        receipt = prior / 'manifests' / (receipt_id + '.json')
        with patch.dict(pilot.PRIOR_REFS, {day: (receipt_id, checksum)}):
            receipt.write_text(json.dumps(good))
            found, meta = pilot.record(self.root, prior, [], day, None)
            self.assertEqual((found, meta['origin'], meta['source']), (raw, 'Phase 1 receipt', 'nse'))
            for change in (dict(source=url.replace('30122025', '29122025')), dict(status='failed'),
                           dict(sha256='0' * 64), dict(request=dict(good['request'], day='2025-12-29'))):
                with self.subTest(change=change), self.assertRaisesRegex(Stop, 'provenance'):
                    receipt.write_text(json.dumps(good | change))
                    pilot.record(self.root, prior, [], day, None)
            receipt.write_text(json.dumps(good))
            (prior / 'objects' / checksum).write_bytes(b'tampered')
            with self.assertRaisesRegex(Stop, 'checksum'):
                pilot.record(self.root, prior, [], day, None)

    def test_hidden_token_input_rules(self):
        tty = Mock(isatty=Mock(return_value=True))
        with patch.object(pilot.sys, 'stdin', Mock(isatty=Mock(return_value=False))):
            with self.assertRaisesRegex(Stop, 'interactive'):
                pilot.hidden_token()
        for value in ('', '   ', 'has space', 'non-ascii-\u00e9', 'tab\tinside'):
            with self.subTest(value=value), patch.object(pilot.sys, 'stdin', tty), \
                    patch.object(pilot, 'getpass', return_value=value):
                with self.assertRaisesRegex(Stop, 'invalid token input'):
                    pilot.hidden_token()
        with patch.object(pilot.sys, 'stdin', tty), patch.object(pilot, 'getpass', return_value=' ab.c-d_e \n'):
            self.assertEqual(pilot.hidden_token(), 'ab.c-d_e')

    def test_audit_hashes_every_local_module_it_imports(self):
        base = Path(pilot.__file__).resolve().parent
        seen, pending = set(), ['coverage_pilot']
        while pending:
            name = pending.pop()
            if name in seen:
                continue
            seen.add(name)
            for node in ast.walk(ast.parse((base / (name + '.py')).read_text())):
                names = ([node.module] if isinstance(node, ast.ImportFrom) and node.module else
                         [a.name for a in node.names] if isinstance(node, ast.Import) else [])
                pending.extend(n for n in names if (base / (n + '.py')).is_file())
        self.assertEqual(set(pilot.IMPLEMENTATION), {n + '.py' for n in seen} | {'requirements.lock'})


if __name__ == '__main__':
    unittest.main()
