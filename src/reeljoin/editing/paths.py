"""Least-cost editing with a minimum number of uninterrupted frames.

The optimizer works on the whole physical frame axis.  Score shards are only
transport envelopes: optimizing each shard on its own and concatenating the
results can stitch together shots that violate ``dwell`` at a shard seam and
makes the chosen camera depend on how the archive happened to split the
delivery.  ``compile_scores`` therefore flattens every normalized shard back to
the ordinal axis and runs one global search.

Ties on total integer cost are resolved by the lexicographically smallest
camera sequence with ``A`` before ``B``.  A forward cost table plus a backward
need table lets reconstruction greedily pick the smallest camera that still
sits on an optimal completion, which gives the exact whole-route tie break
without copying prefixes.
"""
from reeljoin.ingest.contracts import CAMERAS


def advance(state, camera, dwell):
    """Return the next ``(camera, capped run length)`` head, or ``None``.

    ``state`` is the head before the frame: ``(previous camera, run length)``
    with ``(None, 0)`` at the very start.  A camera change is legal only when
    the previous shot has already run for at least ``dwell`` frames.  Run
    length is capped at ``dwell`` because nothing past that changes the rules.
    """
    previous, length = state
    if previous == camera:
        return camera, min(length + 1, dwell)
    if previous is not None and length < dwell:
        return None
    return camera, 1


def _frame_cost(frame, camera, state, fee):
    penalty = frame['scores'][camera]
    if penalty is None:
        return None
    switch_fee = fee if state[0] is not None and state[0] != camera else 0
    return penalty + switch_fee


def optimal(frames, dwell, fee, entry=(None, 0)):
    """Return ``(minimum total cost, lexicographically smallest route)``.

    The route has exactly one camera per frame and every chosen camera is
    available (non-``None``) and reaches a legal shot continuity.  Raises
    ``ValueError`` naming the first frame at which no compliant sequence can
    continue when the axis has no complete legal cut.
    """
    count = len(frames)
    if count == 0:
        return 0, ()

    # forward[t] maps the head state after t frames to its minimum prefix cost
    forward = [{entry: 0}]
    for index, frame in enumerate(frames):
        layer = {}
        for state, cost in forward[index].items():
            for camera in CAMERAS:  # fixed A-before-B order for tie handling
                added = _frame_cost(frame, camera, state, fee)
                if added is None:
                    continue
                nxt = advance(state, camera, dwell)
                if nxt is None:
                    continue
                candidate = cost + added
                previous = layer.get(nxt)
                if previous is None or candidate < previous:
                    layer[nxt] = candidate
        if not layer:
            raise ValueError('no legal sequence through frame ' + str(frame['frame']))
        forward.append(layer)

    # need[t][state] is the minimum cost of frames[t:] starting from ``state``
    need = [None] * (count + 1)
    need[count] = {state: 0 for state in forward[count]}
    for index in range(count - 1, -1, -1):
        table = {}
        frame = frames[index]
        for state in forward[index]:
            best = None
            for camera in CAMERAS:
                added = _frame_cost(frame, camera, state, fee)
                if added is None:
                    continue
                nxt = advance(state, camera, dwell)
                if nxt is None:
                    continue
                tail = need[index + 1].get(nxt)
                if tail is None:
                    continue
                candidate = added + tail
                if best is None or candidate < best:
                    best = candidate
            table[state] = best
        need[index] = table

    total = need[0].get(entry)
    if total is None:
        raise ValueError('no legal sequence through the complete frame axis')

    route = []
    state = entry
    remaining = total
    for index, frame in enumerate(frames):
        for camera in CAMERAS:
            added = _frame_cost(frame, camera, state, fee)
            if added is None:
                continue
            nxt = advance(state, camera, dwell)
            if nxt is None:
                continue
            tail = need[index + 1].get(nxt)
            if tail is None:
                continue
            if added + tail == remaining:
                route.append(camera)
                state = nxt
                remaining = tail
                break
        else:  # pragma: no cover - the tables guarantee an optimal move
            raise ValueError('optimal reconstruction lost its continuation')
    return total, tuple(route)


def axis_frames(reel):
    """Flatten a normalized reel's shards into physical frame order."""
    return [frame for shard in reel['shards'] for frame in shard]


def compile_scores(reel):
    """Plan one global cut over the whole axis, independent of shard layout."""
    frames = axis_frames(reel)
    cost, route = optimal(frames, reel['dwell'], reel['fee'])
    return {'cost': cost, 'route': list(route)}
