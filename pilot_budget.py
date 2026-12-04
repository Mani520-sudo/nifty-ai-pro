"""Single local pilot ledger. Reserve before dispatch/read, including retries and errors."""
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import fcntl
from hashlib import sha256
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import ssl
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener

from acquire import NoRedirect, publish
from pilot_sessions import SESSIONS

ATTEMPTS = 30
BYTE_LIMIT = 20 * 1024**2
CANDLE_LIMIT = 8
CHUNK = 64 * 1024
# Read-only egress allowlist: NSE daily index report and Upstox v3 NIFTY 50 index candles
# (1 or 5 minutes, one registered day). No order, expired-derivative or other route.
ROUTES = {
    'nse': re.compile(r'https://archives\.nseindia\.com/content/indices/ind_close_all_'
                      r'(?P<d>\d\d)(?P<m>\d\d)(?P<y>\d{4})\.csv', re.ASCII),
    'upstox': re.compile(r'https://api\.upstox\.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/'
                         r'minutes/[15]/(?P<y>\d{4})-(?P<m>\d\d)-(?P<d>\d\d)/(?P=y)-(?P=m)-(?P=d)',
                         re.ASCII),
}
HOSTS = {'nse': 'archives.nseindia.com', 'upstox': 'api.upstox.com'}


class Stop(Exception):
    """Only locally defined messages and numeric HTTP codes may be displayed."""


def approved(req, source):
    """Refuse before any attempt is reserved. The bearer token is sent to Upstox only.

    The connection target (scheme, host, request path) must match the approved URL, so a
    request altered after construction (for example by set_proxy) is also refused.
    """
    match = source in ROUTES and ROUTES[source].fullmatch(req.full_url)
    if (not match or (req.type, req.host) != ('https', HOSTS[source])
            or req.selector != req.full_url.removeprefix('https://' + HOSTS[source])
            or req.get_method() != 'GET' or req.data is not None
            or '{y}-{m}-{d}'.format(**match.groupdict()) not in SESSIONS):
        raise Stop('request outside the approved read-only route allowlist')
    # Accept only the exact headers produced by the two fixed adapters. Inspect both
    # dictionaries (header_items() can hide duplicate keys); no caller Host override,
    # cookies, proxy credentials, alternate casing or unredirected headers.
    headers = dict(req.headers)
    if req.unredirected_hdrs:
        raise Stop('request outside the approved read-only route allowlist')
    if source == 'nse':
        valid = not headers
    else:
        auth = headers.get('Authorization', '')
        valid = (set(headers) == {'Authorization', 'Accept', 'User-agent'}
                 and headers['Accept'] == 'application/json'
                 and headers['User-agent'] == 'NIFTY-AI-PRO/1.1'
                 and isinstance(auth, str)
                 and re.fullmatch(r'Bearer [!-~]+', auth, re.ASCII) is not None)
    if not valid:
        raise Stop('request outside the approved read-only route allowlist')
    return headers


def encoded(value):
    return json.dumps(value, sort_keys=True, indent=2, allow_nan=False).encode()


def digest(raw):
    return sha256(raw).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def exclusive(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / 'lock').open('a') as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop('another local pilot is running') from None
        yield


class Budget:
    def __init__(self, root, plan):
        self.root = root
        self.path = root / 'ledger.json'
        marker = root / 'preregistration.json'
        # Losing the ledger must never create a fresh allowance.
        if marker.exists() and not self.path.is_file():
            raise Stop('existing pilot ledger is missing')
        if self.path.exists():
            self.events = json.loads(self.path.read_bytes())
            if not marker.is_file() or marker.read_bytes() != encoded(plan):
                raise Stop('pilot preregistration mismatch')
        else:
            self.events = []
            self.save()
            publish(marker, encoded(plan))

    def save(self):
        with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as f:
            f.write(encoded(self.events))
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, self.path)
        fd = os.open(self.root, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def totals(self):
        return dict(attempts=len(self.events), bytes_charged=sum(e['bytes'] for e in self.events),
                    candle_slots=sum(e['slot'] for e in self.events),
                    candle_http_200=sum(e['source']=='upstox' and e.get('http')==200 for e in self.events))

    def reserve(self, key, source, url):
        totals = self.totals()
        if totals['attempts'] >= ATTEMPTS or totals['bytes_charged'] >= BYTE_LIMIT:
            raise Stop('shared request or byte allowance exhausted')
        if source == 'upstox' and totals['candle_slots'] >= CANDLE_LIMIT:
            raise Stop('historical candle response allowance exhausted')
        if any(e['result']=='in flight' for e in self.events):
            raise Stop('interrupted request; review the existing ledger before continuing')
        if any(e['key']==key and e['slot'] for e in self.events):
            raise Stop('candle response already received or transport outcome uncertain')
        event = dict(key=key, source=source, url=url, utc=now(), bytes=0,
                     slot=source=='upstox', result='in flight')
        self.events.append(event)
        self.save()
        return event

    def read(self, stream, event):
        length = stream.headers.get('Content-Length')
        if length is not None and not length.isascii():
            raise Stop('invalid response length')
        if length is not None and not length.isdecimal():
            raise Stop('invalid response length')
        expected = None if length is None else int(length)
        remaining = BYTE_LIMIT - self.totals()['bytes_charged']
        if expected is not None and expected > remaining:
            raise Stop('declared body exceeds remaining byte allowance')
        body = bytearray()
        while expected is None or len(body) < expected:
            size = min(CHUNK, remaining)
            if expected is not None:
                size = min(size, expected - len(body))
            if size == 0:
                raise Stop('stream reached cumulative byte ceiling')
            # A power loss or partial read may overcharge this chunk, never undercharge.
            event['bytes'] += size
            self.save()
            chunk = stream.read(size)
            event['bytes'] -= size - len(chunk)
            self.save()
            if len(chunk) > size:
                raise Stop('stream returned more than the requested bytes')
            if not chunk:
                if expected is not None:
                    raise Stop('truncated response')
                break
            body.extend(chunk)
            remaining -= len(chunk)
        return bytes(body)

    def fetch(self, req, key, source, opener=None, sleep=time.sleep):
        headers = approved(req, source)
        url = req.full_url
        opener = opener or build_opener(ProxyHandler({}), NoRedirect(),
                                        HTTPSHandler(context=ssl.create_default_context()))
        for attempt in range(3):
            event = self.reserve(key, source, url)
            try:
                try:
                    # urllib mutates Request headers during dispatch; use a fresh canonical
                    # request on each retry rather than reusing those mutations.
                    response = opener.open(Request(url, headers=headers, method="GET"), timeout=25)
                except HTTPError as exc:
                    response = exc
                with response:
                    status = response.getcode()
                    event['http'] = status
                    event['slot'] = source=='upstox' and 200 <= status < 300
                    self.save()
                    # Discard HTTP error bodies; never retain or log provider error text.
                    body = self.read(response, event)
                    retry = response.headers.get('Retry-After')
                if status == 404:
                    event['result'] = 'HTTP 404'
                    self.save()
                    return None
                if status in (429, 500, 502, 503, 504) and attempt < 2:
                    event['result'] = f'HTTP {status}'
                    self.save()
                    delay = 2**attempt
                    if retry:
                        try:
                            delay = int(retry) if retry.isdecimal() else (
                                parsedate_to_datetime(retry)-datetime.now(timezone.utc)).total_seconds()
                        except (ValueError, OverflowError, TypeError):
                            raise Stop('unrecognized retry window') from None
                    if delay > 60:
                        raise Stop('defer until provider retry window expires')
                    sleep(max(0, delay))
                    continue
                if status != 200:
                    raise Stop(f'HTTP {status}')
                secret = headers.get('Authorization', '').removeprefix('Bearer ')
                if secret and secret.encode() in body:
                    raise Stop('credential material in response')
                if source=='upstox':
                    try:
                        success = json.loads(body)['status']=='success'
                    except (KeyError, TypeError, ValueError):
                        success = False
                    if not success:
                        raise Stop('provider did not confirm success; review access and entitlement')
                checksum = digest(body)
                publish(self.root / source / 'objects' / checksum, body)
                event.update(result='stored', sha256=checksum, received_utc=now())
                self.save()
                return body
            except (URLError, OSError, HTTPException):
                event['result'] = 'transport failure'
                self.save()
                raise Stop('transport failure; inspect connectivity before rerunning') from None
            except Stop as exc:
                event['result'] = str(exc)
                self.save()
                raise
