"""Account-wide, crash-conservative reservations for the consolidated runner."""
from contextlib import closing
import sqlite3
from uuid import uuid4

from acquire import publish
from pilot_budget import Stop, exclusive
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

    def close(self):
        self.conn.close()

    def reserve(self, plan, budget, maximum):
        # Independent store locks can coexist. Serialize the shared read/check/charge.
        limits(budget)
        if type(maximum) is not int or maximum <= 0:
            raise ValueError('reservation must be a positive byte bound')
        with self.conn:
            self.conn.execute('BEGIN IMMEDIATE')
            for scope, cap in ((None,LIFETIME),(plan,budget)):
                count, used = self.conn.execute(
                    'SELECT count(*),coalesce(sum(bytes),0) FROM reservations WHERE ? IS NULL OR plan=?',
                    (scope,scope)).fetchone()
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
