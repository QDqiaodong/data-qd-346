"""Coalesce alert transitions into durable notification batches."""
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass


@dataclass(frozen=True)
class Notification:
    batch_id: int
    group: str
    active: tuple


def _tick(value):
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError('tick must be a nonnegative SQLite integer')
    return value


def _name(value):
    if not isinstance(value, str) or not value:
        raise ValueError('expected a nonempty name')
    return value


class AlertGroups:
    def __init__(self, path, delay):
        self._path = path
        self._delay = _tick(delay)
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, delay INTEGER, tick INTEGER)')
            db.execute('INSERT OR IGNORE INTO settings VALUES (1, ?, 0)', (delay,))
            if db.execute('SELECT delay FROM settings').fetchone()[0] != delay:
                raise ValueError('delay differs from the stored configuration')
            db.execute('CREATE TABLE IF NOT EXISTS active (grp TEXT, alert TEXT, PRIMARY KEY(grp, alert))')
            db.execute('CREATE TABLE IF NOT EXISTS due (grp TEXT PRIMARY KEY, tick INTEGER)')
            db.execute('CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, '
                       'grp TEXT, payload TEXT)')

    def _connect(self):
        return sqlite3.connect(self._path)

    @staticmethod
    def _advance_clock(db, tick):
        if not db.execute('UPDATE settings SET tick=? WHERE tick<=?', (tick, tick)).rowcount:
            raise ValueError('tick precedes the last accepted operation')

    def update(self, group, alert, active, now):
        """Schedule the group's current state when its membership changes."""
        group, alert, now = _name(group), _name(alert), _tick(now)
        if type(active) is not bool:
            raise ValueError('active must be a bool')
        with closing(self._connect()) as db, db:
            self._advance_clock(db, now)
            operation = ('INSERT OR IGNORE INTO active VALUES (?, ?)' if active else
                         'DELETE FROM active WHERE grp=? AND alert=?')
            changed = db.execute(operation, (group, alert)).rowcount
            if changed and not db.execute('SELECT 1 FROM due WHERE grp=?', (group,)).fetchone():
                due = _tick(now + self._delay)
                db.execute('INSERT INTO due VALUES (?, ?)', (group, due))
            return bool(changed)

    def flush(self, now):
        """Persist exactly one batch per due group and return the new batches."""
        now = _tick(now)
        with closing(self._connect()) as db, db:
            self._advance_clock(db, now)
            batches = []
            for (group,) in db.execute('SELECT grp FROM due WHERE tick<=? ORDER BY tick, grp', (now,)):
                active = tuple(row[0] for row in db.execute(
                    'SELECT alert FROM active WHERE grp=? ORDER BY alert', (group,)))
                cursor = db.execute('INSERT INTO outbox(grp, payload) VALUES (?, ?)',
                                    (group, json.dumps(active)))
                batches.append(Notification(cursor.lastrowid, group, active))
            db.execute('DELETE FROM due WHERE tick<=?', (now,))
            return tuple(batches)

    def pending(self):
        with closing(self._connect()) as db:
            return tuple(Notification(batch_id, group, tuple(json.loads(payload)))
                         for batch_id, group, payload in db.execute('SELECT * FROM outbox ORDER BY id'))

    def acknowledge(self, batch_id):
        if _tick(batch_id) == 0:
            raise ValueError('expected a positive batch ID')
        with closing(self._connect()) as db, db:
            return bool(db.execute('DELETE FROM outbox WHERE id=?', (batch_id,)).rowcount)
