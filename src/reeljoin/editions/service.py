"""Compare routes and measured damage on the same fixed source axis."""
from reeljoin.editing import evaluate

from .records import same_axis


def compare(left, right):
    if left['clip'] != right['clip'] or not same_axis(left, right):
        raise ValueError('comparison requires two editions of the same clip axis')
    original = evaluate(right['frames'], left['route'], right['dwell'], right['fee'])
    current = evaluate(right['frames'], right['route'], right['dwell'], right['fee'])
    changes = []
    for row, before, after in zip(right['frames'], left['route'], right['route'], strict=True):
        if before != after:
            changes.append({'frame': row['frame'], 'old_camera': before, 'new_camera': after,
                            'old_score_in_new': row['scores'][before], 'new_score': row['scores'][after]})
    return {'clip': left['clip'], 'from': left['revision'], 'to': right['revision'],
            'original_at_new_scores': original, 'new': current, 'changes': changes}


def catalogue(state, clip):
    result = []
    for name, edition in sorted(state['clips'][clip].items()):
        report = edition['review']
        result.append({'revision': name, 'length': len(edition['frames']), 'cut_count': report['cut_count'],
                       'legal': report['legal'], 'reported_cost': edition['cost']})
    return {'clip': clip, 'editions': result}


def project_current(cut, version):
    """Audit a delivered cut at the latest damage readings without altering provenance."""
    from .artifact import verify_cut

    if not verify_cut(cut) or cut['clip'] != version['clip'] or len(cut['frames']) != len(version['frames']):
        raise ValueError('cannot evaluate a cut on another source axis')
    route = [frame['camera'] for frame in cut['frames']]
    result = evaluate(version['frames'], route, version['dwell'], version['fee'])
    revisions = {}
    for delivered, reading in zip(cut['frames'], version['frames'], strict=True):
        revision = delivered['revision']
        group = revisions.setdefault(revision, {'count': 0, 'reported': 0, 'rescored': 0, 'missing': []})
        group['count'] += 1
        group['reported'] += delivered['score']
        updated = reading['scores'][delivered['camera']]
        if updated is None:
            group['missing'].append(delivered['frame'])
        else:
            group['rescored'] += updated
    return {'clip': cut['clip'], 'digest': cut['digest'], 'compared_to': version['revision'],
            'review': result, 'material_by_edition': revisions}


def selections(record):
    """Build a file manifest for the currently published cutting list."""
    rows = []
    for frame, camera in zip(record['frames'], record['route'], strict=True):
        rows.append({'frame': frame['frame'], 'camera': camera, 'asset': frame['assets'][camera],
                     'score': frame['scores'][camera]})
    return {'clip': record['clip'], 'revision': record['revision'], 'legal': record['review']['legal'],
            'total': record['review']['total'], 'assets': rows}


def shot_revisions(cut):
    """Report whether changes in source edition also coincide with camera cuts."""
    from .artifact import verify_cut

    if not verify_cut(cut):
        raise ValueError('cut is not backed by delivered receipts')
    joins = []
    frames = cut['frames']
    for left, right in zip(frames, frames[1:]):
        if left['revision'] != right['revision']:
            joins.append({'frame': right['frame'], 'from': left['revision'], 'to': right['revision'],
                          'left_asset': left['asset'], 'right_asset': right['asset'],
                          'changes_camera': left['camera'] != right['camera']})
    return {'reader': cut['reader'], 'joins': joins, 'digest': cut['digest']}


def common_assets(left, right):
    if left['clip'] != right['clip'] or not same_axis(left, right):
        raise ValueError('reel variants do not share an axis')
    present = []
    replaced = []
    unavailable = []
    for first, second in zip(selections(left)['assets'], selections(right)['assets'], strict=True):
        number = first['frame']
        if second['score'] is None:
            unavailable.append(number)
        elif first['asset'] == second['asset'] and first['camera'] == second['camera']:
            present.append(number)
        else:
            replaced.append({'frame': number, 'original': first['asset'], 'revised': second['asset']})
    return {'clip': left['clip'], 'common': present, 'replaced': replaced, 'unavailable': unavailable}
