"""Material issued by the desk and historical evidence remain tied to receipt identity."""
from reeljoin.editing import advance
from reeljoin.editions import digest
from reeljoin.ingest import bounded


def load_frame(reader, item, token, position):
    if position >= len(item['frames']):
        raise ValueError('no frames remain')
    camera = reader['route'][position]
    entry = advance((reader['camera'], reader['length']), camera, item['dwell'])
    if entry is None:
        raise ValueError('physical cut violates shot dwell')
    frame = item['frames'][position]
    score = frame['scores'][camera]
    if score is None:
        raise ValueError('planned camera unavailable')
    reader['camera'], reader['length'] = entry
    receipt = {'token': token, 'frame': frame['frame'], 'camera': camera, 'revision': item['revision'],
               'asset': frame['assets'][camera], 'score': score}
    reader['receipts'][token] = receipt
    return receipt


def history(reader, after=0, limit=100):
    count = len(reader['receipts'])
    position = bounded(after, 0, count, 'receipt cursor')
    capacity = bounded(limit, 1, 1024, 'receipt page size')
    tickets = list(reader['receipts'].values())[position:position + capacity]
    return {'receipts': tickets, 'cursor': position + len(tickets), 'more': position + len(tickets) < count}


def asset(reader, source_index, token):
    receipt = reader['receipts'][token]
    original = source_index[receipt['revision']]
    frame = original['frames'][receipt['frame'] - 1]
    camera = receipt['camera']
    if (receipt['asset'], receipt['score']) != (frame['assets'][camera], frame['scores'][camera]):
        raise ValueError('stored receipt does not match original material')
    content = {'identity': receipt['asset'], 'clip': reader['clip'], 'frame': receipt['frame'],
               'camera': camera, 'source_edition': receipt['revision']}
    return {'delivery': receipt, 'material': content, 'checksum': digest(content)}


def compare_next(reader, record):
    """Inspect the published next frame alongside the actual tape reader head."""
    position = len(reader['receipts'])
    if position == len(record['frames']):
        return {'cursor': position, 'next': None, 'active_camera': reader['camera']}
    target = record['frames'][position]
    # When inspecting the edition the session is currently committed to, the
    # effective route may be a relay suffix planned from the real prefix; an
    # explicitly named other revision always shows that edition's own plan.
    if record['revision'] == reader['revision'] and position < len(reader['route']):
        proposed = reader['route'][position]
    else:
        proposed = record['route'][position]
    qualities = []
    for camera, penalty in target['scores'].items():
        blocked = advance((reader['camera'], reader['length']), camera, record['dwell']) is None
        qualities.append({'camera': camera, 'penalty': penalty, 'immediate_cut_permitted': not blocked,
                          'available': penalty is not None, 'published_choice': proposed == camera})
    return {'cursor': position, 'next': target['frame'], 'edition': record['revision'],
            'active_camera': reader['camera'], 'past_dwell': reader['length'], 'sources': qualities}


def investigate(reader, records, start, stop):
    """Read original material on a bounded receipt interval for a delivered timeline."""
    available = len(reader['receipts'])
    first = bounded(start, 1, available, 'evidence start')
    last = bounded(stop, first, available, 'evidence end')
    tokens = [row['token'] for row in reader['receipts'].values() if first <= row['frame'] <= last]
    return {'from': first, 'through': last, 'materials': [asset(reader, records, token) for token in tokens]}


def receipt_index(reader):
    """Report the physical range and exact token count for each source edition."""
    acc = {}
    for row in reader['receipts'].values():
        edition = row['revision']
        if edition not in acc:
            acc[edition] = {'first': row['frame'], 'last': row['frame'], 'count': 0, 'cameras': {}}
        entry = acc[edition]
        entry['last'] = row['frame']
        entry['count'] += 1
        camera = row['camera']
        entry['cameras'][camera] = entry['cameras'].get(camera, 0) + 1
    return {'clip': reader['clip'], 'current': reader['revision'], 'issued_by_edition': acc}
