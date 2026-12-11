"""Build scored repair material for the archive exerciser."""
from random import Random

from reeljoin.ingest import CAMERAS, bounded


def options(body):
    width = bounded(body.get('frames', 20), 2, 400, 'trial frames')
    count = bounded(body.get('runs', 8), 1, 100, 'trial runs')
    seed = bounded(body.get('seed', 175), 0, 2 ** 32 - 1, 'trial seed')
    return width, count, seed


def scored(width, seed):
    random = Random(seed)
    tag = f'session-{seed}-{width}'
    captured = []
    for frame in range(1, width + 1):
        scores = {camera: random.randrange(16) for camera in CAMERAS}
        if frame % 7 == 0:
            scores['B'] = None
        captured.append({'frame': frame, 'scores': scores,
                         'assets': {camera: f'{tag}-{frame}-{camera}' for camera in CAMERAS}})
    return {'clip': tag, 'revision': 'first', 'dwell': 3, 'fee': 2, 'shards': [captured]}


def reshape(reel, random):
    frames = reel['shards'][0]
    groups = []
    cursor = 0
    while cursor < len(frames):
        length = random.randrange(1, 5)
        group = frames[cursor:cursor + length]
        random.shuffle(group)
        groups.append(group)
        cursor += length
    random.shuffle(groups)
    return {**reel, 'shards': groups}
