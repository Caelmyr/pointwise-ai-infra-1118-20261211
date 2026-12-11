"""Score an actual choice of cameras against the reel's rules and available frames."""
from reeljoin.ingest import CAMERAS

from .paths import advance


def evaluate(frames, route, dwell, fee, entry=(None, 0)):
    if len(frames) != len(route):
        raise ValueError('each reviewed frame requires exactly one camera')
    penalty = 0
    cuts = 0
    issues = []
    for row, camera in zip(frames, route, strict=True):
        if camera not in CAMERAS:
            raise ValueError('unknown camera in cut list')
        proposed = advance(entry, camera, dwell)
        if proposed is None:
            issues.append({'frame': row['frame'], 'problem': 'dwell', 'previous': entry[0],
                           'length': entry[1], 'camera': camera})
        score = row['scores'][camera]
        if score is None:
            issues.append({'frame': row['frame'], 'problem': 'masked', 'camera': camera})
        else:
            penalty += score
        cuts += entry[0] not in (None, camera)
        entry = proposed if proposed is not None else (camera, 1)
    return {'legal': not issues, 'frame_penalty': penalty, 'cut_count': cuts,
            'cut_cost': fee * cuts, 'total': penalty + fee * cuts, 'issues': issues,
            'tail': {'camera': entry[0], 'length': entry[1]}}


def shots(frames, route):
    if len(frames) != len(route):
        raise ValueError('shot report cannot skip a frame')
    runs = []
    for frame, camera in zip(frames, route, strict=True):
        if runs and runs[-1]['camera'] == camera:
            runs[-1]['last'] = frame['frame']
            runs[-1]['frames'] += 1
        else:
            runs.append({'camera': camera, 'first': frame['frame'], 'last': frame['frame'], 'frames': 1})
    return runs


def crossing_map(frames, route, boundaries):
    """Explain which transitions at feed seams start or continue a real shot."""
    lookup = set(boundaries)
    if len(frames) != len(route):
        raise ValueError('a seam report requires a complete route')
    transitions = []
    shot = 0
    previous = None
    for row, camera in zip(frames, route, strict=True):
        if previous is not None and row['frame'] in lookup:
            transitions.append({'frame': row['frame'], 'previous': previous, 'next': camera,
                                'prior_length': shot, 'switch': previous != camera})
        shot = shot + 1 if previous == camera else 1
        previous = camera
    return transitions


def repair_work(frames, route, dwell, fee, threshold):
    report = evaluate(frames, route, dwell, fee)
    flags = []
    for row, camera in zip(frames, route, strict=True):
        scores = row['scores']
        score = scores[camera]
        alternatives = {source: value for source, value in scores.items() if value is not None and source != camera}
        if score is None or score > threshold:
            flags.append({'frame': row['frame'], 'camera': camera, 'score': score, 'alternatives': alternatives})
    return {'review': report, 'over_threshold': flags, 'threshold': threshold}


def longest_run(routes):
    active = None
    longest = {}
    count = 0
    for camera in routes:
        count = count + 1 if camera == active else 1
        active = camera
        if camera not in longest or count > longest[camera]:
            longest[camera] = count
    return longest
