"""Least-cost editing with a minimum number of uninterrupted frames."""


def advance(state, camera, dwell):
    previous, length = state
    if previous == camera:
        return camera, min(length + 1, dwell)
    if previous is not None and length < dwell:
        return None
    return camera, 1


def optimal(frames, dwell, fee, entry=(None, 0)):
    """Use a rank per path frontier to break ties without copying long prefixes."""
    if not frames:
        return 0, ()
    states = {entry: (0, 0)}
    journals = []
    for frame in frames:
        choices = {}
        for previous, (cost, rank) in states.items():
            for camera, penalty in frame['scores'].items():
                if penalty is None:
                    continue
                current = advance(previous, camera, dwell)
                if current is None:
                    continue
                extra = fee if previous[0] not in (None, camera) else 0
                candidate = (cost + extra + penalty, rank, previous)
                if current not in choices or candidate[:2] < choices[current][:2]:
                    choices[current] = candidate
        if not choices:
            raise ValueError('no legal sequence through frame ' + str(frame['frame']))
        ordered = sorted(choices, key=lambda state: (choices[state][1], state[0]))
        states = {state: (choices[state][0], rank) for rank, state in enumerate(ordered)}
        journals.append({state: detail[2] for state, detail in choices.items()})
    winner = min(states, key=states.get)
    cost = states[winner][0]
    route = []
    for previous in reversed(journals):
        route.append(winner[0])
        winner = previous[winner]
    route.reverse()
    return cost, tuple(route)


def compile_scores(reel):
    total = 0
    route = []
    for shard in reel['shards']:
        cost, choices = optimal(shard, reel['dwell'], reel['fee'])
        total += cost
        route.extend(choices)
    return {'cost': total, 'route': route}
