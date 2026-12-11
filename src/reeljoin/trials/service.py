"""Run repeatable repair, performance and segmentation exercises."""
from math import ceil
from random import Random
from time import perf_counter
import tracemalloc

from reeljoin.archive import apply
from reeljoin.editing import preview
from reeljoin.playback import operate

from .fixtures import options, reshape, scored


def demo(path, body):
    width, _, seed = options(body)
    reel = scored(width, seed)
    label = reel['clip']

    def exercise(state):
        if label in state['readers']:
            return {'existing': True, 'cut': operate(state, 'artifact', {'reader': label})}
        plan = operate(state, 'publish', reel)
        operate(state, 'begin', {'reader': label, 'clip': label, 'revision': 'first'})
        for index in range(1, width + 1):
            operate(state, 'deliver', {'reader': label, 'token': f'frame-{index}'})
        output = operate(state, 'finish', {'reader': label})
        return {'existing': False, 'cut': output, 'composed_cost': plan['review']['total']}
    return apply(path, exercise, action='demo', reader=label)


def bench(body):
    width, repeat, seed = options(body)
    data = [scored(width, seed + index) for index in range(repeat)]
    metrics = []
    tracemalloc.start()
    start = perf_counter()
    try:
        for ticket in data:
            before = perf_counter()
            preview(ticket)
            metrics.append(perf_counter() - before)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    spent = perf_counter() - start
    return {'length': width, 'runs': repeat, 'elapsed': spent, 'frames_per_second': width * repeat / spent,
            'p95_ms': sorted(metrics)[ceil(repeat * 0.95) - 1] * 1000, 'peak_bytes': peak}


def fuzz(body):
    width, repeat, seed = options(body)
    random = Random(seed)
    runs = []
    for index in range(repeat):
        whole = scored(width, seed + index)
        reordered = reshape(whole, random)
        first = preview(whole)
        split = preview(reordered)
        changed = [position for position, (a,b) in enumerate(zip(first['route'], split['route'], strict=True),1)
                   if a != b]
        runs.append({'seed': seed + index, 'changed': changed, 'segments': len(reordered['shards']),
                     'cost_delta': split['review']['total'] - first['review']['total'],
                     'illegal_switches': [row['frame'] for row in split['review']['issues']]})
    return {'length': width, 'runs': repeat, 'affected': sum(bool(row['changed']) for row in runs), 'details': runs}


def sizing(body):
    width, repeat, seed = options(body)
    if width > 200:
        raise ValueError('trial must leave room to double its archive size')
    low = bench({'frames': width, 'runs': repeat, 'seed': seed})
    high = bench({'frames': width * 2, 'runs': repeat, 'seed': seed})
    return {'small': low, 'large': high, 'p95_ratio': high['p95_ms'] / low['p95_ms'],
            'memory_ratio': high['peak_bytes'] / low['peak_bytes']}


def playback_check(path, body):
    """Practice requesting the same frame twice, then continuing on the physical cursor."""
    width, _, seed = options(body)
    reel = scored(width, seed)
    name = 'retry-' + reel['clip']

    def practice(state):
        if name not in state['readers']:
            operate(state, 'publish', reel)
            operate(state, 'begin', {'reader': name, 'clip': reel['clip'], 'revision': reel['revision']})
        token = {'reader': name, 'token': 'start'}
        first = operate(state, 'deliver', token)
        second = operate(state, 'deliver', token)
        progress = operate(state, 'status', {'reader': name})
        material = operate(state, 'download', token)
        return {'reader': name, 'identical': first == second, 'progress': progress, 'material': material}
    return apply(path, practice, 'exercise', name)


def surface(body):
    """Measure how changing editorial change fees affects a real test clip."""
    width, _, seed = options(body)
    reel = scored(width, seed)
    release = []
    for fee in (0, 1, 2, 5, 10, 20):
        result = preview({**reel, 'fee': fee})
        review = result['review']
        release.append({'fee': fee, 'camera_changes': review['cut_count'], 'frame_penalty': review['frame_penalty'],
                        'total': review['total'], 'shots': result['shots']})
    return {'clip': reel['clip'], 'length': width, 'choices': release}


def significant(body):
    width, repeat, seed = options(body)
    suite = fuzz({'frames': width, 'runs': repeat, 'seed': seed})
    return {'choice_changes': sum(len(entry['changed']) for entry in suite['details']),
            'seam_breaks': sum(len(entry['illegal_switches']) for entry in suite['details']),
            'worst_cost_delta': max(entry['cost_delta'] for entry in suite['details']),
            'unchanged_seeds': [entry['seed'] for entry in suite['details'] if not entry['changed']],
            'width': width, 'sample_size': repeat}


def mask_review(body):
    """Observe the real optimizer's selected material at deliberate camera dropouts."""
    width, _, seed = options(body)
    reel = scored(width, seed)
    masked = [row['frame'] for row in reel['shards'][0] if row['scores']['B'] is None]
    result = preview(reel)
    return {'clip': reel['clip'], 'masks': masked,
            'selections': [{'frame': index, 'camera': result['route'][index - 1]} for index in masked],
            'legal': result['review']['legal'], 'length': width}


def replay_receipts(path, body):
    width, _, seed = options(body)
    reel = scored(width, seed)
    name = 'walk-' + reel['clip']

    def execute(state):
        if name not in state['readers']:
            operate(state,'publish',reel)
            operate(state,'begin',{'reader':name,'clip':reel['clip'],'revision':'first'})
        delivered = []
        for index in range(1, min(5, width) + 1):
            token = {'reader':name, 'token':f'walk-{index}'}
            delivered.append(operate(state,'deliver',token))
        for receipt in reversed(delivered):
            retry = operate(state,'deliver',{'reader':name,'token':receipt['token']})
            if retry != receipt:
                raise ValueError('retried token changed its original source')
        return {'reader': name, 'delivered': delivered, 'state': operate(state, 'status', {'reader':name})}
    return apply(path, execute, action='walk', reader=name)
