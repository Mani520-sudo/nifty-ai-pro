"""Upstox V3 read-only transport and normalization."""
import json
import math
import re
from urllib.parse import urlencode, urlsplit
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

from google.protobuf.message import DecodeError
from . import MarketDataFeedV3_pb2 as schema
from websockets.sync.client import connect

INDEX = 'NSE_INDEX|Nifty 50'
VIX = 'NSE_INDEX|India VIX'
API = 'https://api.upstox.com'
AUTHORIZE = '/v3/feed/market-data-feed/authorize'
CONTRACT = '/v2/option/contract'
OPTIONS = CONTRACT + '?' + urlencode({'instrument_key': INDEX})
FUTURES = '/v2/instruments/search?' + urlencode({'query': 'NIFTY', 'exchanges': 'NSE', 'segments': 'FO',
                                                  'instrument_types': 'FUT', 'records': 30})
MAX_BYTES = 8 * 1024 * 1024


class ProviderError(Exception):
    """Safe operational error with no credential-bearing details."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def news_path(category):
    if category != 'instrument_keys':
        raise ProviderError('invalid approved news category')
    return '/v2/news?' + urlencode({'category': category, 'instrument_keys': INDEX,
                                    'page_number': 1, 'page_size': 10})


class Denied(ProviderError):
    pass


class RateLimited(ProviderError):
    def __init__(self, retry_after):
        super().__init__('provider rate limit')
        self.retry_after = retry_after


def read_rest(token, path, guard=lambda: 10):
    if path not in (AUTHORIZE, OPTIONS, FUTURES,
                    news_path('instrument_keys')):
        raise ProviderError('REST route outside recorder scope')
    try:
        req = Request(API + path, headers={'Authorization': 'Bearer ' + token,
                                          'Accept': 'application/json'})
        with build_opener(NoRedirect()).open(req, timeout=min(10, guard())) as response:
            raw = bytearray()
            while len(raw) <= MAX_BYTES:
                guard()
                chunk = response.read1(min(65536, MAX_BYTES + 1 - len(raw)))
                if not chunk:
                    break
                raw.extend(chunk)
            guard()
        if len(raw) > MAX_BYTES:
            raise ProviderError('REST response exceeds size limit')
        value = json.loads(raw)
        if value['status'] != 'success':
            raise ProviderError('REST request unsuccessful')
        return value['data']
    except HTTPError as error:
        if error.code == 429:
            raise RateLimited(error.headers.get('Retry-After')) from None
        if 300 <= error.code < 400 or error.code in (401, 403, 402):
            raise Denied('authorization, pricing or rate-limit stop') from None
        raise ProviderError('REST request failed') from None
    except (OSError, ValueError, KeyError, TypeError):
        raise ProviderError('REST request failed') from None


def websocket_url(url, allowed_host):
    try:
        parsed = urlsplit(url)
        valid = (parsed.scheme == 'wss' and parsed.hostname == allowed_host
                 and parsed.netloc == allowed_host and not parsed.fragment
                 and bool(parsed.path) and bool(parsed.query))
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise Denied('feed endpoint outside reviewed scope')
    return url


def subscribe(url, keys, guard):
    socket = connect(url, open_timeout=min(10, guard()), close_timeout=2, max_size=MAX_BYTES)
    try:
        guard()
        socket.send(json.dumps({'guid': str(uuid4()), 'method': 'sub',
                                'data': {'mode': 'full', 'instrumentKeys': keys}}).encode())
    except BaseException:
        socket.close()
        raise
    return socket


def fields(message, names):
    # Proto3 implicit defaults cannot distinguish a missing scalar from a zero.
    return {name: getattr(message, name) for name in names
            if getattr(message, name) != 0 and math.isfinite(getattr(message, name))}


def decode(raw, keys, received_ms, stale_ms):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
        raise ProviderError('invalid feed frame')
    try:
        batch = schema.FeedResponse.FromString(raw)
    except DecodeError:
        raise ProviderError('malformed protobuf frame') from None
    if batch.currentTs <= 0 or batch.type not in (schema.initial_feed, schema.live_feed, schema.market_info):
        raise ProviderError('missing feed timestamp or unknown frame type')
    if batch.type == schema.market_info:
        if batch.feeds or not batch.HasField('marketInfo'):
            raise ProviderError('missing market status')
        return batch.currentTs, 'market_status', dict(batch.marketInfo.segmentStatus), []
    if not batch.feeds:
        raise ProviderError('empty feed update')
    kind = 'snapshot' if batch.type == schema.initial_feed else 'update'
    observations = []
    for key, feed in sorted(batch.feeds.items()):
        if key not in keys:
            raise ProviderError('unsubscribed instrument')
        union = feed.WhichOneof('FeedUnion')
        body = feed
        if union == 'fullFeed':
            subtype = feed.fullFeed.WhichOneof('FullFeedUnion')
            if not subtype:
                raise ProviderError('missing full feed body')
            body = getattr(feed.fullFeed, subtype)
        elif union == 'firstLevelWithGreeks':
            body = feed.firstLevelWithGreeks
        elif union != 'ltpc':
            raise ProviderError('missing feed body')
        data = fields(body.ltpc, ('ltp', 'ltt', 'ltq', 'cp'))
        if hasattr(body, 'vtt'):
            data.update(fields(body, ('vtt', 'oi', 'iv')))
            data['greeks'] = fields(body.optionGreeks, ('delta', 'gamma', 'theta', 'vega'))
            if hasattr(body, 'marketLevel') and len(body.marketLevel.bidAskQuote) > 5:
                raise ProviderError('depth exceeds requested full mode')
            levels = body.marketLevel.bidAskQuote if hasattr(body, 'marketLevel') else (
                [body.firstDepth] if body.HasField('firstDepth') else [])
            data['depth'] = [fields(level, ('bidP', 'askP', 'bidQ', 'askQ')) for level in levels]
            if data['depth']:
                data['best'] = data['depth'][0]
        age = received_ms - batch.currentTs
        best = data.get('best', {})
        quote_fields = ('bidP', 'askP', 'bidQ', 'askQ')
        quality = 'fresh_envelope'
        if age < 0 or age > stale_ms:
            quality = 'timestamp_outside_tolerance'
        elif key in (INDEX, VIX) and data.get('ltp', 0) <= 0:
            quality = 'missing_index_value'
        elif key not in (INDEX, VIX) and (
            any(best.get(name, 0) <= 0 for name in quote_fields) or best['bidP'] > best['askP']
        ):
            quality = 'missing_or_invalid_book'
        observations.append({'key': key, 'provider_ms': batch.currentTs, 'received_ms': received_ms,
                             'quote_timestamp': None, 'sequence': None, 'quality': quality,
                             'book_freshness': 'unknown', 'absent_scalar_semantics': 'unknown_or_proto3_default',
                             'data': data})
    return batch.currentTs, kind, {}, observations


def derivative_key(key):
    return isinstance(key, str) and re.fullmatch(r'NSE_FO\|[0-9]+', key)
