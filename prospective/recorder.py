"""Session scheduling, reviewed scope, and recorder CLI."""
import argparse
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
from threading import Event
import time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
from websockets.exceptions import WebSocketException

from . import provider
from .store import Halt, Journal, canonical, private_directory

IST = ZoneInfo('Asia/Kolkata')
PERMISSIONS = ('read_only', 'account_entitlement', 'local_capture', 'retention', 'independent_review')
MAX_CONFIG = 1024 * 1024


def load(path):
    with path.open('rb') as stream:
        raw = stream.read(MAX_CONFIG + 1)
    if len(raw) > MAX_CONFIG:
        raise Halt('control file too large')
    return json.loads(raw)


def instant():
    return datetime.now(timezone.utc)


def epoch(value):
    return int(value.timestamp() * 1000)


def parse_time(value):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise Halt('timestamps must have an offset')
    return parsed


def integer(config, key, low, high):
    value = config[key]
    if type(value) is not int or not low <= value <= high:
        raise Halt('invalid reviewed limit: ' + key)
    return value


def settings(root):
    return load(root / 'scope.json')


def approval(root, scope, now):
    review = load(root / 'approval.json')
    machine = Path('/etc/machine-id').read_text().strip()
    if (review['scope_sha256'] != sha256(canonical(scope)).hexdigest()
            or not machine or review['machine_sha256'] != sha256(machine.encode()).hexdigest()
            or any(review.get(permission) is not True for permission in PERMISSIONS)
            or type(review.get('incremental_inr')) is not int or review['incremental_inr'] != 0
            or any(not isinstance(review.get(key), str) or not review[key].strip()
                   for key in ('reviewer', 'rights_evidence', 'entitlement_evidence'))
            or not parse_time(review['approved_at']) <= now < parse_time(review['expires_at'])):
        raise Halt('current reviewed local rights and zero-cost approval required')
    return parse_time(review['expires_at'])


def sessions(scope):
    windows = []
    for day, bounds in scope['sessions'].items():
        date.fromisoformat(day)
        opening, closing = map(parse_time, bounds)
        if (opening.astimezone(IST).date().isoformat() != day
                or closing.astimezone(IST).date().isoformat() != day
                or not timedelta(0) < closing - opening <= timedelta(hours=9)
                or any(opening < end and closing > start for start, end, _ in windows)):
            raise Halt('invalid reviewed calendar window')
        windows.append((opening, closing, day))
    if not windows or not isinstance(scope['calendar_evidence'], str) or not scope['calendar_evidence'].strip():
        raise Halt('dated reviewed calendar required')
    return sorted(windows)


def contract_master(scope, day):
    master = scope['masters'][day]
    if not isinstance(master['source'], str) or not master['source'].strip():
        raise Halt('point-in-time master evidence required')
    as_of = parse_time(master['as_of'])
    opening = parse_time(scope['sessions'][day][0])
    if as_of > opening or as_of.astimezone(IST).date().isoformat() != day:
        raise Halt('same-day master must be available by session open')
    rows = master['contracts']
    cap = integer(scope, 'max_subscriptions', 5, 500)
    keys = [row['instrument_key'] for row in rows]
    if len(keys) + 2 > cap or len(set(keys)) != len(keys):
        raise Halt('invalid subscription scope')
    kinds = set()
    for row in rows:
        key = row['instrument_key']
        kind = row['instrument_type']
        strike = row.get('strike_price')
        if (not provider.derivative_key(key) or kind not in ('CE', 'PE', 'FUT')
                or row['underlying_key'] != provider.INDEX or row['segment'] != 'NSE_FO'
                or date.fromisoformat(row['expiry']) < date.fromisoformat(day)
                or type(row['lot_size']) is not int or row['lot_size'] <= 0
                or (kind != 'FUT' and (type(strike) not in (int, float) or strike <= 0))):
            raise Halt('invalid dated contract identity')
        kinds.add(kind)
    if kinds != {'CE', 'PE', 'FUT'}:
        raise Halt('reviewed scope requires calls, puts and futures')
    return master, [provider.INDEX, provider.VIX, *keys]


def verify_options(rows, published):
    if not isinstance(published, list):
        raise Halt('invalid REST contract master')
    observed = {row['instrument_key']: row for row in published}
    names = ('instrument_type', 'expiry', 'strike_price', 'lot_size', 'segment', 'underlying_key')
    for row in rows:
        if row['instrument_type'] == 'FUT':
            continue
        remote = observed.get(row['instrument_key'], {})
        if any(remote.get(name) != row[name] for name in names):
            raise Halt('approved option identity differs from current REST master')


def sync_clock():
    result = subprocess.run(['timedatectl', 'show', '--property=NTPSynchronized', '--value'],
                            check=False, capture_output=True, timeout=5, text=True)
    if result.returncode or result.stdout.strip() != 'yes':
        raise Halt('system clock synchronization unconfirmed')


def read_token():
    directory = Path(os.environ['CREDENTIALS_DIRECTORY'])
    path = directory / 'upstox_token'
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise Halt('protected systemd credential required')
    with path.open('r', encoding='ascii') as stream:
        token = stream.read(8193).strip()
    if not re.fullmatch(r'[A-Za-z0-9._~+/=-]{12,8192}', token):
        raise Halt('invalid analytics token format')
    return token


class Capture:
    def __init__(self, journal, day, keys, stale_ms):
        self.journal = journal
        self.day = day
        self.keys = frozenset(keys)
        self.stale_ms = stale_ms
        self.previous_server_ms = None

    def record_gap(self, reason, received_ms, **details):
        self.journal.write(self.day, 'gap', received_ms,
                           {'reason': reason, 'received_ms': received_ms, **details})

    def accept(self, raw, received_ms):
        try:
            timestamp, kind, status, rows = provider.decode(raw, self.keys, received_ms, self.stale_ms)
        except provider.ProviderError:
            self.record_gap('malformed_or_out_of_scope', received_ms)
            return False
        previous = self.previous_server_ms
        if previous is not None and (timestamp < previous or timestamp - previous > self.stale_ms):
            self.record_gap('provider_timestamp_discontinuity', received_ms,
                            previous_provider_ms=previous, provider_ms=timestamp)
        self.previous_server_ms = timestamp
        # Frame identity excludes local receipt time. A retransmission keeps the first receipt.
        observations = [{key: value for key, value in row.items()
                         if key not in ('received_ms', 'quality')} for row in rows]
        return self.journal.write(self.day, kind, received_ms,
                                  {'provider_ms': timestamp, 'received_ms': received_ms,
                                   'status': status, 'observations': rows},
                                  identity=[timestamp, status, observations])


def collect(root, scope, opening, closing, day, stop, *, clock=instant,
            rest=provider.read_rest, dial=provider.subscribe, clock_check=sync_clock, token_reader=read_token, controls=None):
    master, keys = contract_master(scope, day)
    rest_cap = integer(scope, 'max_rest_requests', 2, 100)
    connections = integer(scope, 'max_connections', 1, 20)
    stale_ms = integer(scope, 'stale_ms', 100, 120000)
    retention = integer(scope, 'retention_days', 1, 365)
    host = scope['feed_host']
    if not re.fullmatch(r'[a-z0-9.-]+\.upstox\.com', host):
        raise Halt('reviewed Upstox feed hostname required')
    expires = approval(controls or root, scope, clock())
    deadline = min(closing, expires)
    active = lambda: not stop.is_set() and opening <= clock() < deadline
    if not active():
        return
    clock_check()
    with Journal(root, integer(scope, 'max_disk_bytes', 16 * 1024**2, 100 * 1024**3)) as journal:
        journal.prune((date.fromisoformat(day) - timedelta(days=retention - 1)).isoformat())
        capture = Capture(journal, day, keys, stale_ms)
        previous = journal.latest(day)
        if previous is not None:
            capture.record_gap('process_restarted', epoch(clock()), last_receipt_ms=previous)
        token = token_reader()
        contracts_verified = False
        backoff = 2
        while active():
            clock_check()
            try:
                if not contracts_verified:
                    journal.spend(day, 'REST', rest_cap)
                    published = rest(token, provider.CONTRACT + '?' + urlencode({'instrument_key': provider.INDEX}))
                    verify_options(master['contracts'], published)
                    journal.write(day, 'master', epoch(clock()), master, identity=master)
                    news = scope.get('news')
                    if news is not None and active():
                        if not isinstance(news.get('rights_evidence'), str) or not news['rights_evidence'].strip():
                            raise Halt('separate news metadata rights evidence required')
                        path = provider.news_path(news['category'])
                        journal.spend(day, 'REST', rest_cap)
                        items = rest(token, path)
                        received = epoch(clock())
                        if not isinstance(items, list):
                            raise Halt('unrecognized news response')
                        for item in items:
                            published_at = item['published_time']
                            link = item['article_link']
                            if not isinstance(published_at, (str, int)) or not isinstance(link, str) or not link:
                                raise Halt('invalid news item metadata')
                            metadata = {'published_time': published_at,
                                        'link_sha256': sha256(link.encode()).hexdigest()}
                            journal.write(day, 'news_metadata', received, metadata, identity=metadata)
                    contracts_verified = True
                if not active():
                    return
                journal.spend(day, 'REST', rest_cap)
                authorization = rest(token, provider.AUTHORIZE)
                url = provider.websocket_url(authorization.get('authorized_redirect_uri') or authorization.get('authorizedRedirectUri'), host)
                if not active():
                    return
                journal.spend(day, 'connection', connections)
                with dial(url, keys) as socket:
                    last = time.monotonic()
                    clock_due = last + 30
                    while active():
                        current = time.monotonic()
                        if current >= clock_due:
                            clock_check()
                            clock_due = current + 30
                        try:
                            raw = socket.recv(timeout=min(1, max(0.01, (deadline - clock()).total_seconds())))
                        except TimeoutError:
                            if time.monotonic() - last > max(15, stale_ms / 1000):
                                raise provider.ProviderError('feed idle')
                            continue
                        if active() and capture.accept(raw, epoch(clock())):
                            last = time.monotonic()
                            backoff = 2
                        elif time.monotonic() - last > max(15, stale_ms / 1000):
                            raise provider.ProviderError('no usable feed')
            except provider.Denied:
                raise Halt('provider access or rate-limit stop') from None
            except Halt:
                raise
            except (provider.ProviderError, OSError, WebSocketException):
                capture.record_gap('transport_interrupted', epoch(clock()))
                capture.previous_server_ms = None
                stop.wait(min(backoff, max(0, (deadline - clock()).total_seconds())))
                backoff = min(backoff * 2, 60)


def run(root):
    controls = Path(os.environ['CREDENTIALS_DIRECTORY'])
    scope = settings(controls)
    windows = sessions(scope)
    stop = Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    for opening, closing, day in windows:
        while not stop.is_set() and instant() < opening:
            stop.wait(min(30, max(0, (opening - instant()).total_seconds())))
        if stop.is_set():
            break
        if instant() < closing:
            collect(root, scope, opening, closing, day, stop, controls=controls)


def replay(root, source):
    keys = [provider.INDEX, provider.VIX, 'NSE_FO|1', 'NSE_FO|2', 'NSE_FO|3']
    import tempfile
    from base64 import b64decode
    with tempfile.TemporaryDirectory(dir=root, prefix='synthetic-') as temp:
        with Journal(Path(temp), 16 * 1024**2) as journal:
            capture = Capture(journal, '2000-01-01', keys, 1000)
            with source.open('rb') as stream:
                while row := stream.readline(MAX_CONFIG + 1):
                    if len(row) > MAX_CONFIG:
                        raise Halt('synthetic replay frame too large')
                    fixture = json.loads(row)
                    capture.accept(b64decode(fixture['protobuf_base64'], validate=True), fixture['received_ms'])
            return dict(journal.db.execute('SELECT kind, COUNT(*) FROM events GROUP BY kind'))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('action', choices=('run', 'status', 'dry-run', 'replay', 'prune'))
    parser.add_argument('--synthetic-file', type=Path)
    args = parser.parse_args()
    try:
        root_path = args.root.resolve() if args.root == Path("/var/lib/nifty-prospective") else args.root
        root = private_directory(root_path)
        if args.action == 'run':
            run(root)
        elif args.action == 'prune':
            scope = settings(Path(os.environ['CREDENTIALS_DIRECTORY']))
            days = integer(scope, 'retention_days', 1, 365)
            cutoff = instant().astimezone(IST).date() - timedelta(days=days-1)
            if (root / 'recorder.sqlite').exists():
                with Journal(root, integer(scope, 'max_disk_bytes', 16 * 1024**2, 100 * 1024**3)) as journal:
                    journal.prune(cutoff.isoformat())
        elif args.action == 'status':
            database = root / 'recorder.sqlite'
            if database.is_file():
                with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as db:
                    print(json.dumps(dict(db.execute('SELECT kind, COUNT(*) FROM events GROUP BY kind'))))
            else:
                print('No recorder database')
        elif args.action == 'replay':
            print(json.dumps(replay(root, args.synthetic_file)))
        else:
            scope = settings(root)
            print(json.dumps({day: len(contract_master(scope, day)[1])
                              for _, _, day in sessions(scope)}, sort_keys=True))
    except Halt as error:
        parser.exit(1, f'Recorder stopped: {error}\n')
    except Exception:
        parser.exit(1, 'Recorder stopped: invalid local configuration or runtime failure\n')


if __name__ == '__main__':
    main()
