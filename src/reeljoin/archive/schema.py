"""Index format and validated state serialization."""
import json

VERSION = 1
DDL = (
    'CREATE TABLE IF NOT EXISTS reel (key INTEGER PRIMARY KEY CHECK(key=1), body TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, action TEXT NOT NULL, subject TEXT, '
    'before_count INTEGER, after_count INTEGER, edition TEXT)',
)


def initialize(db):
    revision = db.execute('PRAGMA user_version').fetchone()[0]
    if revision not in (0, VERSION):
        raise ValueError('unsupported archive schema')
    for query in DDL:
        db.execute(query)
    if revision == 0:
        db.execute(f'PRAGMA user_version={VERSION}')


def deserialize(row):
    if row is None:
        return {'clips': {}, 'readers': {}}
    value = json.loads(row[0])
    if (not isinstance(value, dict) or not isinstance(value.get('clips'), dict)
            or not isinstance(value.get('readers'), dict)):
        raise ValueError('archive index does not contain a reel catalogue')
    return value


def serialize(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
