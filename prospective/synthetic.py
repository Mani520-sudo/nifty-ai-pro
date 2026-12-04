"""Generate a self-contained, expired dry-run scope and Protobuf replay fixture."""
from base64 import b64encode
import json
from pathlib import Path
import sys

from .provider import INDEX, schema
from .store import private_directory


def main():
    root = private_directory(Path(sys.argv[1]))
    day = '2000-01-03'
    rows = []
    for number, kind in enumerate(('CE', 'PE', 'FUT'), 1):
        rows.append(dict(instrument_key=f'NSE_FO|{number}', instrument_type=kind,
                         underlying_key=INDEX, expiry='2000-01-27', strike_price=100,
                         segment='NSE_FO', lot_size=25))
    scope = dict(sessions={day: [day+'T09:15:00+05:30', day+'T15:30:00+05:30']},
                 masters={day: dict(source='synthetic only', as_of=day+'T08:00:00+05:30', contracts=rows)},
                 calendar_evidence='synthetic only', feed_host='fixture.upstox.com',
                 max_rest_requests=4, max_connections=2, max_subscriptions=5,
                 max_disk_bytes=16777216, retention_days=1, stale_ms=1000)
    with (root/'scope.json').open('x') as output:
        json.dump(scope, output)
    message = schema.FeedResponse(currentTs=946866600000, type=schema.live_feed)
    message.feeds['NSE_FO|1'].fullFeed.marketFF.marketLevel.bidAskQuote.add(bidP=10, askP=11, bidQ=5, askQ=5)
    with (root/'synthetic.ndjson').open('x') as output:
        for raw in (message.SerializeToString(), message.SerializeToString(), b'invalid'):
            print(json.dumps(dict(received_ms=message.currentTs, protobuf_base64=b64encode(raw).decode())), file=output)


if __name__ == '__main__':
    main()
