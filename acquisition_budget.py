"""Account-wide, crash-conservative reservations for the consolidated runner."""
from contextlib import closing
import json
import re
import sqlite3
import time
from uuid import uuid4

from acquire import publish
from pilot_budget import Stop, encoded, exclusive
from warehouse_fetch import Journal
from warehouse_plan import CAPS


LIFETIME = {'operations': CAPS['attempts'], 'bytes': CAPS['response_bytes']}


def limits(values):
    if (not isinstance(values, dict) or set(values) != set(LIFETIME)
            or any(type(v) is not int or not 0 < v <= LIFETIME[k] for k,v in values.items())):
        raise ValueError('invalid acquisition budget')
    return values


class AccountBudget:
    def __init__(self, directory):
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        Journal.require_private_owner(directory)
        db = directory/'usage.sqlite'
        anchor = Journal.anchor(directory)
        with exclusive(directory):
            if not anchor.exists():
                if db.exists():
                    raise Stop('missing account budget registration')
                identity = uuid4().hex
                publish(anchor, identity.encode())
                with closing(sqlite3.connect(db)) as conn, conn:
                    conn.execute('CREATE TABLE identity (id TEXT PRIMARY KEY)')
                    conn.execute('INSERT INTO identity VALUES (?)',(identity,))
                    conn.execute('CREATE TABLE reservations (id INTEGER PRIMARY KEY, plan TEXT, bytes INTEGER, settled INTEGER DEFAULT 0)')
                    conn.execute('CREATE INDEX by_plan ON reservations(plan)')
            if not db.is_file():
                raise Stop('missing account budget; restore original backup')
            self.conn = sqlite3.connect(db.as_uri()+'?mode=rw', uri=True)
            if self.conn.execute('SELECT id FROM identity').fetchall() != [(anchor.read_text(),)]:
                self.close()
                raise Stop('replaced account budget')

            with self.conn:
                self.conn.execute('CREATE TABLE IF NOT EXISTS opening (singleton INTEGER PRIMARY KEY CHECK(singleton=1), evidence BLOB, approval TEXT)')
                self.conn.execute('CREATE TABLE IF NOT EXISTS holds (source TEXT, plan TEXT, attempt INTEGER, PRIMARY KEY(source,plan,attempt))')
                self.conn.execute('CREATE TABLE IF NOT EXISTS cooldowns (source TEXT PRIMARY KEY, plan TEXT, until REAL)')

    def reconcile(self, record, approval):
        """Freeze disjoint pre-runner use once, alongside all existing reservations."""
        if (not isinstance(record,dict) or set(record)!={'warehouse','earlier_pilots','all_prior_usage_reviewed'}
                or record['all_prior_usage_reviewed'] is not True):
            raise Stop('reviewed prior consumption required')
        for name in ('warehouse','earlier_pilots'):
            item = record[name]
            if (set(item)!={'operations','bytes','evidence_sha256'}
                    or not re.fullmatch('[0-9a-f]{64}',item['evidence_sha256'])
                    or any(type(item[k]) is not int or item[k]<0 for k in ('operations','bytes'))):
                raise Stop('invalid reconciliation evidence')
        if record['warehouse']['operations']<120 or record['warehouse']['bytes']<37192461:
            raise Stop('reconciliation omits recorded warehouse usage')
        evidence = encoded(record)
        with self.conn:
            self.conn.execute('BEGIN IMMEDIATE')
            saved = self.conn.execute('SELECT evidence FROM opening').fetchone()
            if saved is None:
                self.conn.execute('INSERT INTO opening VALUES (1,?,?)',(evidence,approval))
            elif saved[0]!=evidence:
                raise Stop('account reconciliation differs from immutable opening balance')

    def require_open(self, source):
        held = self.conn.execute('SELECT attempt FROM holds WHERE source=?',(source,)).fetchone()
        if held:
            raise Stop(f'{source} suspended by attempt {held[0]} in its original registration')

    def close(self):
        self.conn.close()

    def reserve(self, plan, budget, maximum, source=None):
        # Independent store locks can coexist. Serialize the shared read/check/charge.
        limits(budget)
        if type(maximum) is not int or maximum <= 0:
            raise ValueError('reservation must be a positive byte bound')
        with self.conn:
            self.conn.execute('BEGIN IMMEDIATE')
            self.require_open(source)
            cooldown = self.conn.execute('SELECT plan,until FROM cooldowns WHERE source=?',(source,)).fetchone()
            if cooldown and cooldown[0]!=plan and cooldown[1]>time.time():
                raise Stop('provider retry window still active')
            opening = self.conn.execute('SELECT evidence FROM opening').fetchone()
            if opening is None:
                raise Stop('reviewed opening balance required before dispatch')
            records = json.loads(opening[0])
            for scope, cap in ((None,LIFETIME),(plan,budget)):
                count, used = self.conn.execute(
                    'SELECT count(*),coalesce(sum(bytes),0) FROM reservations WHERE ? IS NULL OR plan=?',
                    (scope,scope)).fetchone()
                if scope is None:
                    count += sum(records[k]['operations'] for k in ('warehouse','earlier_pilots'))
                    used += sum(records[k]['bytes'] for k in ('warehouse','earlier_pilots'))
                if count >= cap['operations'] or maximum > cap['bytes'] - used:
                    raise Stop('plan or cumulative acquisition budget exhausted')
            return self.conn.execute('INSERT INTO reservations(plan,bytes) VALUES (?,?)',
                                     (plan,maximum)).lastrowid

    def settle(self, reservation, size):
        if type(size) is not int or size < 0:
            raise ValueError('invalid settled size')
        with self.conn:
            updated = self.conn.execute('UPDATE reservations SET bytes=?,settled=1 WHERE id=? AND settled=0 AND bytes>=?',
                                        (size,reservation,size))
            if updated.rowcount != 1:
                raise Stop('invalid budget settlement')
