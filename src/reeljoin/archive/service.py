"""Cross-check archive progress and export only valid completed cuts."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from reeljoin.editions import manifest, verify_cut
from reeljoin.ingest import bounded, read

from .index import connection, events, snapshot


def ledger(path, after=0, limit=100):
    bounded(after, 0, 2 ** 63 - 1, 'ledger cursor')
    bounded(limit, 1, 1024, 'ledger page size')
    records = events(path, after, limit)
    delivered = sum(row['after'] - row['before'] for row in records if row['action'] == 'deliver')
    return {'cursor': records[-1]['id'] if records else after, 'delivered': delivered, 'events': records}


def publish_cut(value, filename, database):
    if not verify_cut(value):
        raise ValueError('only verified cut files can be published')
    target = Path(filename)
    if target.resolve() == Path(database).resolve():
        raise ValueError('cut export must not overwrite the archive')
    pending = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=target.parent, prefix='.cut-', delete=False) as f:
            pending = Path(f.name)
            json.dump(value, f, ensure_ascii=False, sort_keys=True)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        pending.replace(target)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
    return {'file': str(target), 'bytes': target.stat().st_size, 'digest': value['digest']}


def review_cut(path):
    return manifest(read(path))


def inventory(path):
    with connection(path) as db:
        record = snapshot(db)
        position = db.execute('SELECT max(id) FROM events').fetchone()[0] or 0
    readers = []
    for label, reader in sorted(record['readers'].items()):
        receipts = reader['receipts']
        readers.append({'reader': label, 'clip': reader['clip'], 'current_edition': reader['revision'],
                        'issued_frames': len(receipts), 'complete': reader['cut'] is not None,
                        'sources': sorted({row['revision'] for row in receipts.values()})})
    return {'cursor': position, 'catalogue': {clip: sorted(revisions) for clip, revisions in record['clips'].items()},
            'readers': readers}


def provenance(path, clip):
    with connection(path) as db:
        record = snapshot(db)
    editions = record['clips'][clip]
    by_edition = {value: {'issued': 0, 'readers': set(), 'frames': set()} for value in editions}
    for reader_id, reader in record['readers'].items():
        if reader['clip'] != clip:
            continue
        for row in reader['receipts'].values():
            count = by_edition[row['revision']]
            count['issued'] += 1
            count['readers'].add(reader_id)
            count['frames'].add(row['frame'])
    return {'clip': clip, 'editions': {name: {'issued': counts['issued'], 'readers': sorted(counts['readers']),
                                            'frames': sorted(counts['frames'])}
                                      for name, counts in sorted(by_edition.items())}}


def reconciled(path, reader_id):
    """Verify physical receipts against their immutable revisions at one snapshot."""
    with connection(path) as db:
        record = snapshot(db)
        cursor = db.execute('SELECT max(id) FROM events').fetchone()[0] or 0
    reader = record['readers'][reader_id]
    history = list(reader['receipts'].values())
    missed = []
    for entry in history:
        edition = record['clips'][reader['clip']][entry['revision']]
        possible = edition['frames'][entry['frame'] - 1]
        camera = entry['camera']
        if possible['assets'][camera] != entry['asset'] or possible['scores'][camera] != entry['score']:
            missed.append(entry['token'])
    cut_matches = reader['cut'] is None or (verify_cut(reader['cut']) and reader['cut']['frames'] == history)
    return {'reader': reader_id, 'cursor': cursor, 'issued': len(history), 'unmatched': missed,
            'cut_matches_history': cut_matches, 'can_audit': not missed and cut_matches}


def source_events(path, reader_id):
    """Tie revision changes in the journal to the number of already issued frames."""
    with connection(path) as db:
        record = snapshot(db)
        reader = record['readers'][reader_id]
        raw = db.execute('SELECT id,action,after_count,edition FROM events WHERE subject=? '
                         'AND action IN (?,?) ORDER BY id', (reader_id, 'begin', 'adopt')).fetchall()
    switches = [{'cursor': entry[0], 'action': entry[1], 'issued': entry[2], 'edition': entry[3]} for entry in raw]
    return {'reader': reader_id, 'clip': reader['clip'], 'current': reader['revision'], 'switches': switches}


def file_delta(first, second):
    """Compare completed portable edits on their physical frame axis."""
    old = read(first)
    new = read(second)
    if not verify_cut(old) or not verify_cut(new):
        raise ValueError('comparison requires two valid delivered cuts')
    if old['clip'] != new['clip'] or len(old['frames']) != len(new['frames']):
        raise ValueError('completed cuts must share a source timeline')
    changes = []
    for left, right in zip(old['frames'], new['frames'], strict=True):
        if left['asset'] != right['asset'] or left['revision'] != right['revision']:
            changes.append({'frame': left['frame'], 'prior': left['asset'], 'current': right['asset'],
                            'revision_before': left['revision'], 'revision_after': right['revision'],
                            'same_camera': left['camera'] == right['camera']})
    return {'clip': old['clip'], 'changes': changes, 'count': len(changes),
            'original_digest': old['digest'], 'new_digest': new['digest'], 'saved_cost': old['total'] - new['total']}
