"""Read framing without accepting duplicate logical frames or object keys."""
import json
from pathlib import Path

from .contracts import Frame, MAX_DOCUMENT, MAX_FRAMES, MAX_SCORE, bounded, label, require


def object_pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f'duplicate document field {key}')
        seen[key] = value
    return seen


def decode(text):
    return json.loads(text, object_pairs_hook=object_pairs)


def read(path):
    with Path(path).open('rb') as file:
        contents = file.read(MAX_DOCUMENT + 1)
    if len(contents) > MAX_DOCUMENT:
        raise ValueError('archive ticket exceeds document size')
    return decode(contents.decode('utf-8'))


def normalize_input(body):
    require(body, ('clip', 'revision', 'shards', 'dwell', 'fee'))
    clip = label(body['clip'], 'clip')
    revision = label(body['revision'], 'revision')
    dwell = bounded(body['dwell'], 1, 16, 'shot dwell')
    fee = bounded(body['fee'], 0, MAX_SCORE, 'cut penalty')
    shards = body['shards']
    if not isinstance(shards, list) or not 1 <= len(shards) <= MAX_FRAMES:
        raise ValueError('provide a nonempty shard collection')
    assigned = set()
    groups = []
    for source in shards:
        if type(source) is not list or not 1 <= len(source) <= MAX_FRAMES:
            raise ValueError('every shard must contain payload frames')
        selected = []
        for raw in source:
            loaded = Frame.read(raw)
            if loaded.position in assigned:
                raise ValueError('overlapping source frame positions')
            assigned.add(loaded.position)
            selected.append(loaded.export())
        ordered = sorted(selected, key=lambda row: row['frame'])
        if ordered[-1]['frame'] - ordered[0]['frame'] + 1 != len(ordered):
            raise ValueError('shard frames must cover a contiguous range')
        groups.append(ordered)
    if max(assigned) != len(assigned):
        raise ValueError('timeline frames must cover ordinal 1 to length without gaps')
    groups.sort(key=lambda group: group[0]['frame'])
    return {'clip': clip, 'revision': revision, 'dwell': dwell, 'fee': fee, 'shards': groups}
