"""Session scheduling, reviewed scope, and recorder CLI."""
import argparse
import base64
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import stat
from threading import Event
import time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from websockets.exceptions import WebSocketException

from . import provider
from .controls import code_digest, digest, retry_time, store_identity, sync_clock
from .store import Halt, SessionStop, Journal, canonical, private_directory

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
    if (parse_time(review['expires_at']) - parse_time(review['approved_at']) > timedelta(days=30)
            or review.get('code_sha256') != code_digest() or not review.get('rights_id')
            or review.get('raw_frames') is not True
            or (scope.get('news') is not None and review.get('news_metadata') is not True)):
        raise Halt('approval scope, code, permissions or lifetime invalid')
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
    if not scope.get('sessions'):
        raise Halt('reviewed calendar unavailable')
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
    if day not in scope.get('masters', {}):
        raise SessionStop('reviewed daily master missing')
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


def verify_contracts(rows, published, futures=False):
    if not isinstance(published, list):
        raise Halt('invalid REST contract master')
    observed = {row['instrument_key']: row for row in published}
    if len(observed) != len(published):
        raise Halt('ambiguous contract identity')
    names = ('instrument_type', 'expiry', 'lot_size', 'segment', 'underlying_key')
    if not futures:
        names += ('strike_price',)
    for row in rows:
        if (row['instrument_type'] == 'FUT') != futures:
            continue
        remote = observed.get(row['instrument_key'], {})
        if any(remote.get(name) != row[name] for name in names):
            raise Halt('approved contract identity differs from current REST master')


def read_token():
    directory = Path(os.environ['CREDENTIALS_DIRECTORY'])
    path = directory / 'upstox_token'
    if path.is_symlink() or not stat.S_ISREG(path.lstat().st_mode) or path.stat().st_mode & 0o077 or path.stat().st_uid != os.geteuid():
        raise Halt('protected systemd credential required')
    with path.open('r', encoding='ascii') as stream:
        token = stream.read(8193).strip()
    if not re.fullmatch(r'[A-Za-z0-9._~+/=-]{12,8192}', token):
        raise Halt('invalid analytics token format')
    return token


class Capture:
    def __init__(self, journal, day, keys, stale_ms, provenance=None):
        self.journal = journal
        self.day = day
        self.keys = frozenset(keys)
        self.stale_ms = stale_ms
        self.provenance = provenance or {'source': 'synthetic'}
        self.reset()

    def reset(self):
        self.previous_server_ms = None
        self.snapshots = set()
        self.last_seen = {}
        self.reported = set()

    def missing(self, now_ms, connected_ms):
        for key in self.keys - self.reported:
            if now_ms - self.last_seen.get(key, connected_ms) > self.stale_ms:
                self.record_gap('instrument_silent', now_ms, key=key, awaiting_snapshot=key not in self.snapshots)
                self.reported.add(key)

    def record_gap(self, reason, received_ms, **details):
        self.journal.write(self.day, 'gap', received_ms,
                           {'reason': reason, 'received_ms': received_ms, **details})

    def accept(self, raw, received_ms):
        try:
            timestamp, kind, status, rows = provider.decode(raw, self.keys, received_ms, self.stale_ms)
        except provider.ProviderError:
            self.record_gap('malformed_or_out_of_scope', received_ms)
            return False
        raw_hash = sha256(raw).hexdigest()
        payload = {'raw_base64': base64.b64encode(raw).decode(), 'raw_sha256': raw_hash,
                   'schema_sha256': sha256(provider.schema.DESCRIPTOR.serialized_pb).hexdigest(),
                   'provider_ms': timestamp, 'received_ms': received_ms, 'status': status,
                   'observations': rows, 'provenance': self.provenance}
        inserted = self.journal.write(self.day, kind, received_ms, payload, identity=raw_hash)
        if not inserted:
            # A fresh resubscription snapshot can establish baseline state again.
            # Only a subsequent distinct usable frame advances the health timer.
            if kind == 'snapshot' and (self.previous_server_ms is None or timestamp >= self.previous_server_ms):
                self.snapshots.update(row['key'] for row in rows if row['quality'] == 'fresh_envelope')
            return False
        previous = self.previous_server_ms
        if previous is not None and (timestamp < previous or timestamp - previous > self.stale_ms):
            self.record_gap('provider_timestamp_discontinuity', received_ms, previous_provider_ms=previous)
        if previous is not None and timestamp < previous:
            return False
        self.previous_server_ms = timestamp
        healthy = False
        for row in rows:
            key = row['key']
            if row['quality'] != 'fresh_envelope':
                continue
            if kind == 'snapshot':
                self.snapshots.add(key)
            if key in self.snapshots:
                self.last_seen[key] = received_ms
                self.reported.discard(key)
                healthy = True
        return healthy


def checkpoints(scope, opening, day):
    preflight = opening.astimezone(IST).replace(hour=9, minute=0, second=0, microsecond=0)
    if preflight >= opening:
        raise SessionStop('exceptional opening requires reviewed preflight schedule')
    news = scope.get('news')
    slots = []
    if news is not None:
        if not news.get('rights_evidence') or news.get('category') != 'instrument_keys':
            raise Halt('news scope lacks approved metadata rights')
        start = parse_time(news['start_by_day'][day])
        eight = preflight.replace(hour=8)
        if not preflight - timedelta(days=1) < start <= eight:
            raise Halt('invalid overnight news window')
        step = timedelta(minutes=integer(news, 'interval_minutes', 5, 240))
        tick = start
        while tick < preflight - timedelta(minutes=1):
            slots.append(tick)
            tick += step
        slots.append(eight)
    return sorted(set(slots)), preflight


def record_news(journal, day, items, received, news):
    if not isinstance(news.get('publisher_hosts'), list) or not news['publisher_hosts']:
        raise Halt('reviewed news source hosts required')
    if not isinstance(items, list) or len(items) > 10:
        raise Halt('unexpected news page')
    for item in items:
        url = urlsplit(item['article_link'])
        if (url.scheme != 'https' or url.hostname not in news['publisher_hosts'] or url.username
                or url.password or url.port not in (None, 443)):
            continue
        link = 'https://' + url.hostname + url.path
        published = parse_time(item['published_time'])
        if epoch(published) > received:
            continue
        metadata = {'source': 'upstox_news', 'url': link, 'published_time': published.isoformat(),
                    'rights_id': news['rights_evidence'], 'entities': None, 'parent': None, 'revision': None}
        for field in ('entities', 'parent', 'revision'):
            if field in news.get('licensed_fields', []) and field in item:
                metadata[field] = item[field]
        journal.write(day, 'news_metadata', received, metadata, identity=metadata)


def wait_until(target, stop, clock, maintain=None):
    while not stop.is_set() and clock() < target:
        if maintain is not None:
            maintain()
        stop.wait(min(30, max(0, (target-clock()).total_seconds())))


def collect(root, scope, opening, closing, day, stop, *, clock=instant,
            rest=provider.read_rest, dial=provider.subscribe, clock_check=sync_clock,
            token_reader=read_token, controls=None):
    controls = controls or root
    expires = approval(controls, scope, clock())
    review = load(controls / 'approval.json')
    review_id = digest(review)
    master, keys = contract_master(scope, day)
    slots, preflight = checkpoints(scope, opening, day)
    deadline = min(closing, expires)
    data_start = min([preflight, *slots])
    host = scope['feed_host']
    if not re.fullmatch(r'[a-z0-9.-]+\.upstox\.com', host):
        raise Halt('reviewed Upstox feed hostname required')
    caps = {'REST': integer(scope, 'max_rest_requests', 2, 100),
            'connection': integer(scope, 'max_connections', 1, 20)}
    lifetime = {key: integer(scope['lifetime_limits'], key, 1, 100000) for key in caps}
    stale_ms = integer(scope, 'stale_ms', 100, 120000)
    clock_limit = integer(scope, 'clock_tolerance_ms', 1, 5000)
    retention = integer(scope, 'retention_days', 1, 365)
    revoked = Path('/etc/nifty-prospective/REVOKED')

    def guard():
        if revoked.exists():
            raise Halt('local approval revoked')
        if stop.is_set() or clock() >= deadline or clock() < data_start:
            raise SessionStop('outside authorized session or approval interval')
        return max(0.001, (deadline - clock()).total_seconds())

    def measure():
        sample = clock_check()
        if abs(sample['offset_ms']) + sample['uncertainty_ms'] > clock_limit:
            raise SessionStop('clock exceeds reviewed uncertainty limit')
        return sample

    guard()
    provenance = {'source': 'upstox_v3', 'schema': 'MarketDataFeedV3.proto (SDK 2.31.0)',
                  'rights_id': review['rights_id'], 'approval_sha256': review_id,
                  'scope_sha256': digest(scope), 'master_sha256': digest(master),
                  'code_sha256': review['code_sha256'], 'clock': measure()}
    with Journal(root, integer(scope, 'max_disk_bytes', 16*1024**2, 100*1024**3),
                 store_id=store_identity(scope)) as journal:
        stops = dict(journal.db.execute('SELECT kind,value FROM stops'))
        if stops.get('denied') == review_id:
            raise Halt('provider denial requires new independent review')
        if float(stops.get('resume_after', 0)) > clock().timestamp() or stops.get('limited_day') == day:
            raise SessionStop('provider rate-limit cooldown')
        journal.register_retention(day, retention)
        last_prune = None

        def maintain():
            nonlocal last_prune
            today = clock().astimezone(IST).date()
            if today != last_prune:
                journal.prune_reviewed(today)
                last_prune = today
        maintain()
        capture = Capture(journal, day, keys, stale_ms, provenance)
        token = token_reader()

        def request(path):
            guard()
            provenance['clock'] = measure()
            journal.spend(clock().astimezone(IST).date().isoformat(), 'REST', caps['REST'], lifetime['REST'])
            guard()
            try:
                result = rest(token, path, guard)
            except provider.Denied:
                journal.stop('denied', review_id)
                raise Halt('provider refused access or pricing') from None
            except provider.RateLimited as error:
                journal.stop('limited_day', day)
                try:
                    resume = retry_time(clock(), error.retry_after)
                except Halt:
                    journal.stop('denied', review_id)
                    raise
                journal.stop('resume_after', str(resume))
                raise SessionStop('provider rate-limit cooldown') from None
            guard()
            return result

        for slot in slots:
            wait_until(slot, stop, clock, maintain)
            guard()
            if clock() >= min(slot + timedelta(minutes=1), preflight):
                capture.record_gap('news_checkpoint_missed', epoch(clock()), scheduled=slot.isoformat())
                continue
            if journal.write(day, 'news_attempt', epoch(clock()), {'slot': slot.isoformat()}, identity=slot.isoformat()):
                try:
                    items = request(provider.news_path(scope['news']['category']))
                    news_day = clock().astimezone(IST).date().isoformat()
                    journal.register_retention(news_day, retention)
                    record_news(journal, news_day, items, epoch(clock()), scope['news'])
                except provider.ProviderError:
                    capture.record_gap('news_request_failed', epoch(clock()), scheduled=slot.isoformat())

        wait_until(preflight, stop, clock, maintain)
        guard()
        if parse_time(master['as_of']) > clock():
            raise SessionStop('dated master unavailable at preflight')
        for path, futures in ((provider.OPTIONS, False), (provider.FUTURES, True)):
            for attempt in range(3):
                try:
                    published = request(path)
                    verify_contracts(master['contracts'], published, futures)
                    break
                except provider.ProviderError:
                    if attempt == 2:
                        raise SessionStop('contract verification unavailable') from None
                    stop.wait(2 ** attempt)
        journal.write(day, 'master', epoch(clock()), master, identity=master)
        journal.write(day, 'preflight', epoch(clock()), provenance, identity=[day, review_id])
        wait_until(opening, stop, clock, maintain)
        guard()
        last_receipt = journal.latest(day)
        if last_receipt is not None:
            capture.record_gap('process_restarted', epoch(clock()), last_receipt_ms=last_receipt)
        backoff = 2
        while clock() < deadline and not stop.is_set():
            guard()
            provenance['clock'] = measure()
            try:
                authorization = request(provider.AUTHORIZE)
                url = provider.websocket_url(authorization.get('authorized_redirect_uri')
                                             or authorization.get('authorizedRedirectUri'), host)
                journal.spend(day, 'connection', caps['connection'], lifetime['connection'])
                guard()
                def market_guard():
                    remaining = guard()
                    if clock() < opening:
                        raise SessionStop('outside exchange window')
                    return remaining
                market_guard()
                with dial(url, keys, market_guard) as socket:
                    capture.reset()
                    connected = epoch(clock())
                    capture.record_gap('awaiting_connection_snapshot', connected, instruments=keys)
                    last = time.monotonic()
                    clock_due = last + 30
                    while clock() < deadline and not stop.is_set():
                        market_guard()
                        now = time.monotonic()
                        if now >= clock_due:
                            provenance['clock'] = measure()
                            clock_due = now + 30
                        capture.missing(epoch(clock()), connected)
                        if now - last > max(15, stale_ms / 1000):
                            raise provider.ProviderError('no usable feed')
                        try:
                            raw = socket.recv(timeout=min(1, max(0.01, (deadline-clock()).total_seconds())))
                        except TimeoutError:
                            continue
                        market_guard()
                        if capture.accept(raw, epoch(clock())):
                            last = time.monotonic()
                            backoff = 2
            except provider.Denied:
                journal.stop('denied', review_id)
                raise Halt('feed endpoint outside authorization') from None
            except (provider.ProviderError, OSError, WebSocketException) as error:
                response = getattr(error, 'response', None)
                status = getattr(response, 'status_code', None)
                if status in (401, 402, 403):
                    journal.stop('denied', review_id)
                    raise Halt('WebSocket authorization refused') from None
                if status == 429:
                    journal.stop('limited_day', day)
                    try:
                        resume = retry_time(clock(), response.headers.get('Retry-After'))
                    except Halt:
                        journal.stop('denied', review_id)
                        raise
                    journal.stop('resume_after', str(resume))
                    raise SessionStop('WebSocket rate-limit cooldown') from None
                capture.record_gap('transport_interrupted', epoch(clock()))
                stop.wait(min(backoff, max(0, (deadline-clock()).total_seconds())))
                backoff = min(backoff * 2, 60)


def scheduled(root, controls, scope, stop, *, clock=instant, capture=collect):
    for opening, closing, day in sessions(scope):
        try:
            slots, preflight = checkpoints(scope, opening, day)
            wait_until(min([preflight, *slots]), stop, clock)
            if stop.is_set():
                break
            if clock() < closing:
                capture(root, scope, opening, closing, day, stop, controls=controls, clock=clock)
        except SessionStop as exc:
            print(f'{day} session stopped: {exc}', flush=True)


def verify_custody(directory, owner):
    if directory.is_symlink() or directory.stat().st_uid != owner or directory.stat().st_mode & 0o022:
        raise Halt('unsafe administrator control directory')
    for name in ('approval.json', 'scope.json', 'upstox_token'):
        info = (directory / name).lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != owner or info.st_mode & 0o077:
            raise Halt('unsafe administrator control file')


def run(root):
    verify_custody(Path('/etc/nifty-prospective'), 0)
    controls = Path(os.environ['CREDENTIALS_DIRECTORY'])
    stop = Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    scheduled(root, controls, settings(controls), stop)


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
    parser.add_argument('action', choices=('run', 'status', 'dry-run', 'replay', 'prune', 'provision'))
    parser.add_argument('--synthetic-file', type=Path)
    args = parser.parse_args()
    try:
        root_path = args.root.resolve() if args.root == Path("/var/lib/nifty-prospective") else args.root
        root = private_directory(root_path)
        if args.action == 'run':
            run(root)
        elif args.action in ('prune', 'provision'):
            controls = Path(os.environ['CREDENTIALS_DIRECTORY'])
            scope = settings(controls)
            provision = args.action == 'provision'
            if provision:
                approval(controls, scope, instant())
            with Journal(root, integer(scope, 'max_disk_bytes', 16*1024**2, 100*1024**3),
                         store_id=store_identity(scope), provision=provision, maintenance=not provision) as journal:
                if not provision:
                    journal.prune_reviewed(instant().astimezone(IST).date())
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
