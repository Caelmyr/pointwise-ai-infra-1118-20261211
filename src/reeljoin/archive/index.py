"""Coordinates editions, physical receipts and the event table."""
import sqlite3
from contextlib import closing, contextmanager

from .schema import deserialize, initialize, serialize


@contextmanager
def connection(path):
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        initialize(db)
        yield db


def snapshot(db):
    row = db.execute('SELECT body FROM reel WHERE key=1').fetchone()
    return deserialize(row)


def count_of(state, reader):
    if reader not in state['readers']:
        return None
    return len(state['readers'][reader]['receipts'])


def apply(path, callback, action=None, reader=None, clip=None):
    with connection(path) as db:
        state = snapshot(db)
        before = serialize(state)
        delivered = count_of(state, reader)
        result = callback(state)
        encoded = serialize(state)
        if encoded != before:
            db.execute('INSERT OR REPLACE INTO reel VALUES (1,?)', (encoded,))
            if action is not None:
                after = count_of(state, reader)
                edition = state['readers'][reader]['revision'] if after is not None else result.get('revision')
                db.execute('INSERT INTO events (action,subject,before_count,after_count,edition) VALUES (?,?,?,?,?)',
                           (action, reader or clip, delivered, after, edition))
        return result


def events(path, after, limit):
    with connection(path) as db:
        cursor = db.execute('SELECT id, action, subject, before_count, after_count, edition '
                            'FROM events WHERE id > ? ORDER BY id LIMIT ?', (after, limit))
        fields = ('id', 'action', 'subject', 'before', 'after', 'revision')
        return [dict(zip(fields, row, strict=True)) for row in cursor]
