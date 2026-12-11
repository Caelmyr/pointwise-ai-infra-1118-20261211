"""Immutable scored source revisions and their cutting lists."""
from reeljoin.editing import compile_scores, evaluate
from reeljoin.ingest import normalize_input


def timeline(reel):
    return [frame for shard in reel['shards'] for frame in shard]


def edition(reel):
    reel = normalize_input(reel)
    result = compile_scores(reel)
    frames = timeline(reel)
    review = evaluate(frames, result['route'], reel['dwell'], reel['fee'])
    if not review['legal']:
        raise ValueError('no complete compliant cut exists for this score axis')
    return {'clip': reel['clip'], 'revision': reel['revision'], 'dwell': reel['dwell'], 'fee': reel['fee'],
            'cost': result['cost'], 'frames': frames, 'route': result['route'],
            'review': review}


def same_axis(before, after):
    return (before['dwell'], before['fee'], [f['frame'] for f in before['frames']]) == (
        after['dwell'], after['fee'], [f['frame'] for f in after['frames']])


def save(state, normalized):
    item = edition(normalized)
    catalogue = state['clips'].setdefault(item['clip'], {})
    revision = item['revision']
    if revision in catalogue and catalogue[revision] != item:
        raise ValueError('edition identity already has different scores or plan')
    if catalogue and not same_axis(next(iter(catalogue.values())), item):
        raise ValueError('edition cannot change the source axis')
    catalogue[revision] = item
    return item
