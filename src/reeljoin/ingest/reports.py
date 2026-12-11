"""Spot missing camera material, shard boundaries, and corrected damage scores."""
from .contracts import CAMERAS
from .transport import normalize_input


def coverage(body):
    reel = normalize_input(body)
    overview = {camera: {'available': 0, 'masked': []} for camera in CAMERAS}
    holes = []
    limits = []
    for shard in reel['shards']:
        limits.append([shard[0]['frame'], shard[-1]['frame']])
        for row in shard:
            available = [camera for camera, score in row['scores'].items() if score is not None]
            if not available:
                holes.append(row['frame'])
            for camera in CAMERAS:
                if camera in available:
                    overview[camera]['available'] += 1
                else:
                    overview[camera]['masked'].append(row['frame'])
    return {'clip': reel['clip'], 'revision': reel['revision'], 'cameras': overview,
            'shards': limits, 'holes': holes, 'length': limits[-1][-1]}


def compare_inputs(before, after):
    previous = normalize_input(before)
    current = normalize_input(after)
    if previous['clip'] != current['clip']:
        raise ValueError('can only compare revisions of the same reel')
    left = {row['frame']: row for shard in previous['shards'] for row in shard}
    right = {row['frame']: row for shard in current['shards'] for row in shard}
    changes = []
    for number in sorted(left.keys() & right.keys()):
        for camera in CAMERAS:
            old = left[number]['scores'][camera]
            new = right[number]['scores'][camera]
            swaps = left[number]['assets'][camera] != right[number]['assets'][camera]
            if old != new or swaps:
                changes.append({'frame': number, 'camera': camera, 'before': old, 'after': new,
                                'asset_changed': swaps})
    return {'clip': current['clip'], 'damage_changes': changes, 'removed': sorted(left.keys() - right.keys()),
            'added': sorted(right.keys() - left.keys())}


def open_ranges(body):
    reel = normalize_input(body)
    active = {camera: None for camera in CAMERAS}
    ranges = {camera: [] for camera in CAMERAS}
    last = 0
    for shard in reel['shards']:
        for row in shard:
            last = row['frame']
            for camera in CAMERAS:
                if row['scores'][camera] is not None:
                    if active[camera] is None:
                        active[camera] = last
                elif active[camera] is not None:
                    ranges[camera].append({'from': active[camera], 'through': last - 1})
                    active[camera] = None
    for camera, start in active.items():
        if start is not None:
            ranges[camera].append({'from': start, 'through': last})
    return {'clip': reel['clip'], 'revision': reel['revision'], 'ranges': ranges}


def source_totals(body):
    reel = normalize_input(body)
    totals = {camera: {'known':0, 'masked':0, 'penalties':0, 'peak':None} for camera in CAMERAS}
    for shard in reel['shards']:
        for row in shard:
            for camera in CAMERAS:
                value = row['scores'][camera]
                entry = totals[camera]
                if value is None:
                    entry['masked'] += 1
                    continue
                entry['known'] += 1
                entry['penalties'] += value
                if entry['peak'] is None or value > entry['peak']['score']:
                    entry['peak'] = {'frame': row['frame'], 'score': value}
    return totals


def source_sample(body, frames):
    """Read the camera inventory for specific physical frame positions."""
    reel = normalize_input(body)
    axis = [row for shard in reel['shards'] for row in shard]
    if not isinstance(frames, list) or not 1 <= len(frames) <= len(axis):
        raise ValueError('provide a subset of available frame positions')
    if any(type(raw) is not int or not 1 <= raw <= len(axis) for raw in frames):
        raise ValueError('requested frame is outside the source axis')
    if len(set(frames)) != len(frames):
        raise ValueError('source sampling does not repeat frames')
    return {'clip': reel['clip'], 'revision': reel['revision'], 'frames': [axis[i - 1] for i in frames]}


def compare_source_axis(before, after):
    old = coverage(before)
    new = coverage(after)
    if old['clip'] != new['clip']:
        raise ValueError('source coverage comparison needs one clip')
    per_camera = {}
    for name in CAMERAS:
        old_mask = set(old['cameras'][name]['masked'])
        new_mask = set(new['cameras'][name]['masked'])
        per_camera[name] = {'restored': sorted(old_mask - new_mask), 'newly_masked': sorted(new_mask - old_mask),
                            'unchanged_masked': sorted(new_mask & old_mask),
                            'available_change': new['cameras'][name]['available'] - old['cameras'][name]['available']}
    return {'clip': old['clip'], 'length_change': new['length'] - old['length'], 'cameras': per_camera}
