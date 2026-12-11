"""Safe same-axis revision relay for a reader that already holds a prefix.

A new scan of the same physical frame axis may be consumed by a fresh session
directly through ``begin``.  A reading session that has already taken frames
cannot be re-routed by swapping its edition route: the new edition's blank
optimum may start with cameras that are illegal from the actual delivered
head (the trailing shot may still be shorter than ``dwell``) or may require a
camera that the rescan masks at a pending frame.

This module plans the undelivered suffix from the reader's real junction
state.  Delivered receipts are never rewritten: they keep their frame,
camera, asset, score and source revision.  The adopted suffix is installed as
the session's effective route only when the deterministic policy below
accepts it; otherwise the old session stays exactly runnable and the report
explains the tradeoff.
"""
from reeljoin.editing import evaluate, optimal

# Policy reasons / decisions are part of the desk's JSON contract.
ACCEPTED_IMPROVED = 'adopted-improved'
ACCEPTED_EQUIVALENT = 'equivalent-retarget'
REJECTED_EXTRA_CUTS = 'rejected-extra-cuts'
REJECTED_NO_GAIN = 'rejected-no-improvement'
REJECTED_NO_CONTINUATION = 'rejected-no-legal-continuation'


def junction_of(reader):
    """The real tape head after the frames the editor actually took."""
    return reader.get('camera'), reader.get('length') or 0


def prefix_receipts(reader):
    return sorted(reader['receipts'].values(), key=lambda receipt: receipt['frame'])


def _committed_route(reader, cursor):
    """Camera sequence the current effective plan still owes after ``cursor``.

    ``reader['route']`` is always the full axis-aligned effective sequence:
    the published route at ``begin`` and, after an accepted relay, the actual
    delivered prefix cameras concatenated with the safe planned suffix.
    """
    return list(reader['route'][cursor:])


def plan_relay(name, reader, records, revision):
    """Compare the committed suffix with the best safe suffix on ``revision``.

    Returns a plain JSON-ready plan.  The session is not mutated; call
    :func:`commit_relay` when ``plan['adopted']`` is true.
    """
    target = records[revision]
    cursor = len(reader['receipts'])
    entry = junction_of(reader)
    dwell = target['dwell']
    fee = target['fee']
    pending = target['frames'][cursor:]
    committed_route = _committed_route(reader, cursor)

    committed = evaluate(pending, committed_route, dwell, fee, entry=entry)
    candidate = None
    blocked = None
    try:
        cost, route = optimal(pending, dwell, fee, entry=entry)
        review = evaluate(pending, route, dwell, fee, entry=entry)
        if not review['legal']:  # defensive: the optimizer only returns legal routes
            raise ValueError('planned continuation violates shot rules')
        candidate = {
            'revision': revision,
            'route': list(route),
            'total': cost,
            'frame_penalty': review['frame_penalty'],
            'cut_count': review['cut_count'],
            'cut_cost': review['cut_cost'],
            'legal': True,
        }
    except ValueError as error:
        blocked = str(error)

    comparison = {
        'clip': reader['clip'],
        'cursor': cursor,
        'junction': {'camera': entry[0], 'run_length': entry[1]},
        'from_revision': reader['revision'],
        'to_revision': revision,
        'dwell': dwell,
        'fee': fee,
        'committed': {
            'revision': reader['revision'],
            'route': committed_route,
            'total': committed['total'],
            'frame_penalty': committed['frame_penalty'],
            'cut_count': committed['cut_count'],
            'cut_cost': committed['cut_cost'],
            'legal': committed['legal'],
            'issues': committed['issues'],
        },
        'candidate': candidate,
        'blocked_reason': blocked,
    }

    plan = {
        'reader': name,
        'clip': reader['clip'],
        'requested_revision': revision,
        'revision': reader['revision'],
        'cursor': cursor,
        'adopted': False,
        'decision': REJECTED_NO_CONTINUATION,
        'reason': blocked or 'no decision',
        'comparison': comparison,
        'message': '',
    }

    if candidate is None:
        plan['decision'] = REJECTED_NO_CONTINUATION
        plan['reason'] = REJECTED_NO_CONTINUATION
        plan['message'] = (
            f'revision {revision!r} has no compliant continuation from the actual '
            f'prefix junction {entry[0]!r} run {entry[1]} at frame {cursor + 1}; '
            'the committed session is left unchanged and remains deliverable.'
        )
        return plan

    cheaper = candidate['total'] < committed['total']
    cuts_not_increased = candidate['cut_count'] <= committed['cut_count']
    same_route = candidate['route'] == committed_route
    # The mandated comparison prices the committed camera sequence at the new
    # scores.  If that sequence is not playable on the new axis (a masked
    # camera or a dwell break), its total is not a valid comparison baseline;
    # the old session can still finish on its frozen original edition.
    comparable = committed['legal']
    comparison['cost_delta'] = committed['total'] - candidate['total']
    comparison['cut_delta'] = candidate['cut_count'] - committed['cut_count']
    comparison['condition'] = {
        'cheaper': cheaper,
        'cuts_not_increased': cuts_not_increased,
        'committed_legal_at_new_scores': comparable,
        'strictly_improves_without_extra_cuts': comparable and cheaper and cuts_not_increased,
    }

    if same_route and candidate['total'] == committed['total']:
        plan['adopted'] = True
        plan['decision'] = ACCEPTED_EQUIVALENT
        plan['reason'] = ACCEPTED_EQUIVALENT
        plan['revision'] = revision
        plan['message'] = (
            f'new revision {revision!r} keeps the exact committed camera suffix; '
            'undelivered frames are sourced from the new edition.'
        )
    elif comparable and cheaper and cuts_not_increased:
        plan['adopted'] = True
        plan['decision'] = ACCEPTED_IMPROVED
        plan['reason'] = ACCEPTED_IMPROVED
        plan['revision'] = revision
        plan['message'] = (
            f'safe suffix on {revision!r} costs {candidate["total"]} against '
            f'{committed["total"]} for the committed suffix at new scores and uses '
            f'{candidate["cut_count"]} cut(s) versus {committed["cut_count"]}; relay installed.'
        )
    elif not comparable:
        plan['decision'] = REJECTED_NO_GAIN
        plan['reason'] = 'rejected-committed-invalid-at-new-scores'
        plan['message'] = (
            f'the committed suffix is not compliant with revision {revision!r} '
            f'(issues: {committed["issues"]}); the relay is not installed and the '
            'committed session continues on its frozen source edition.'
        )
    elif cheaper:
        plan['decision'] = REJECTED_EXTRA_CUTS
        plan['reason'] = REJECTED_EXTRA_CUTS
        plan['message'] = (
            f'the cheaper suffix on {revision!r} adds '
            f'{candidate["cut_count"] - committed["cut_count"]} camera cut(s) '
            f'({candidate["cut_count"]} vs {committed["cut_count"]}); the conservative '
            'relay policy keeps the committed original session. Candidate remains '
            'available in the comparison for an explicit editorial tradeoff.'
        )
    else:
        plan['decision'] = REJECTED_NO_GAIN
        plan['reason'] = REJECTED_NO_GAIN
        plan['message'] = (
            f'the best suffix on {revision!r} (total {candidate["total"]}) does not '
            f'improve on the committed suffix at new scores (total {committed["total"]}); '
            'the committed session is kept.'
        )
    return plan


def commit_relay(reader, plan):
    """Install an accepted plan: real prefix cameras + planned safe suffix."""
    comparison = plan['comparison']
    revision = plan['requested_revision']
    cursor = comparison['cursor']
    suffix = comparison['candidate']['route']
    prefix_cameras = [receipt['camera'] for receipt in prefix_receipts(reader)]
    reader['revision'] = revision
    reader['route'] = prefix_cameras + list(suffix)
    reader['tail'] = {
        'revision': revision,
        'start': cursor,
        'route': list(suffix),
        'decision': plan['decision'],
    }
    return reader
