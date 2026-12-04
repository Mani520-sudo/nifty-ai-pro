"""Deployment identity, measured time and durable source controls."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import math
from pathlib import Path
import subprocess
from uuid import UUID

from .store import Halt, SessionStop, canonical


def digest(value):
    return sha256(canonical(value)).hexdigest()


def code_digest():
    folder = Path(__file__).resolve().parent
    paths = [*sorted(folder.glob('*.py')), folder.parent / 'requirements-prospective.txt']
    return digest({p.name: sha256(p.read_bytes()).hexdigest() for p in paths})


def store_identity(scope):
    value = scope.get('store_id', '')
    try:
        if str(UUID(value)) != value:
            raise ValueError
    except (TypeError, ValueError):
        raise Halt('reviewed store UUID required') from None
    return value


def sync_clock():
    # chronyc -c emits signed system-time correction, root delay and root dispersion in seconds.
    try:
        row = subprocess.run(['chronyc', '-c', 'tracking'], check=True, capture_output=True,
                             timeout=3, text=True).stdout.strip().split(',')
        # CSV fields: reference ID, name, stratum, reference time, system time,
        # last offset, RMS offset, frequency, residual frequency, skew,
        # root delay, root dispersion, update interval, leap status.
        if len(row) != 14:
            raise ValueError
        offset, delay, dispersion = (float(row[i])*1000 for i in (4, 10, 11))
        if (row[-1] != 'Normal' or not 0 < int(row[2]) < 16
                or row[0].upper() in ('00000000', '7F7F0101')
                or not all(map(math.isfinite, (offset, delay, dispersion))) or min(delay, dispersion) < 0):
            raise ValueError
        return {'offset_ms': offset, 'uncertainty_ms': delay / 2 + dispersion,
                'source': 'chronyc tracking', 'measured_at': datetime.now(timezone.utc).isoformat()}
    except (ValueError, IndexError, OSError, subprocess.SubprocessError):
        raise SessionStop('clock measurement unavailable') from None


def retry_time(now, header):
    # Never retry during this session. Unknown limits require an operator decision.
    if not header:
        return (now + timedelta(days=1)).timestamp()
    try:
        if header.isascii() and header.isdecimal():
            return (now + timedelta(seconds=int(header))).timestamp()
        parsed = parsedate_to_datetime(header)
        if parsed.utcoffset() is not None:
            return max(now.timestamp(), parsed.timestamp())
    except (TypeError, ValueError, OverflowError):
        pass
    raise Halt('unrecognized Retry-After; review required')
