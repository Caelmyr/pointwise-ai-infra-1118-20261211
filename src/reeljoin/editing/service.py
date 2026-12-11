"""Compare the current batch plan and a manual camera assignment."""
from reeljoin.ingest import normalize_input

from .inspection import crossing_map, evaluate, shots
from .paths import compile_scores


def preview(document):
    reel = normalize_input(document)
    plan = compile_scores(reel)
    frames = [row for shard in reel['shards'] for row in shard]
    bounds = [shard[0]['frame'] for shard in reel['shards'][1:]]
    return {'clip': reel['clip'], **plan, 'review': evaluate(frames, plan['route'], reel['dwell'], reel['fee']),
            'shots': shots(frames, plan['route']), 'seams': crossing_map(frames, plan['route'], bounds)}


def examine(document, sequence):
    reel = normalize_input(document)
    frames = [row for items in reel['shards'] for row in items]
    if not isinstance(sequence, list):
        raise ValueError('cut list must be an ordered array of camera names')
    return {'clip': reel['clip'], **evaluate(frames, sequence, reel['dwell'], reel['fee']),
            'shots': shots(frames, sequence)}


def damage(document, threshold):
    """Help the preservation editor distinguish unavoidable from avoidable damage."""
    from reeljoin.ingest import bounded
    from .inspection import longest_run, repair_work

    limit = bounded(threshold, 0, 10 ** 15, 'damage threshold')
    reel = normalize_input(document)
    frames = [frame for shard in reel['shards'] for frame in shard]
    route = compile_scores(reel)['route']
    report = repair_work(frames, route, reel['dwell'], reel['fee'], limit)
    unavoidable = [row['frame'] for row in report['over_threshold']
                   if all(other > limit for other in row['alternatives'].values())]
    return {'clip': reel['clip'], **report, 'unavoidable': unavoidable, 'longest': longest_run(route)}


def range_cost(document, start, stop):
    """Let an editor examine a stand-alone extraction on the full source axis."""
    from reeljoin.ingest import bounded
    from .paths import optimal

    reel = normalize_input(document)
    frames = [frame for shard in reel['shards'] for frame in shard]
    first = bounded(start, 1, len(frames), 'range start')
    last = bounded(stop, first, len(frames), 'range end')
    segment = frames[first - 1:last]
    cost, route = optimal(segment, reel['dwell'], reel['fee'])
    return {'from': first, 'through': last, 'minimum_cost': cost, 'route': list(route), 'shots': shots(segment, route)}


def alternate_costs(document, start, end):
    """Compare an unrestricted extraction with keeping one camera for its whole run."""
    report = range_cost(document, start, end)
    reel = normalize_input(document)
    selected = [frame for shard in reel['shards'] for frame in shard if start <= frame['frame'] <= end]
    each = {}
    for source in ('A', 'B'):
        costs = [frame['scores'][source] for frame in selected]
        each[source] = {'missing': sum(value is None for value in costs),
                        'total': sum(costs) if all(value is not None for value in costs) else None}
    return {**report, 'single_camera': each}
