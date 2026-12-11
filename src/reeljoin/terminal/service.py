"""Run archive operations from the command line or the editing desk."""
from reeljoin.archive import apply, file_delta, inventory, ledger, provenance, publish_cut, reconciled, review_cut, source_events
from reeljoin.editing import alternate_costs, damage, examine, preview, range_cost
from reeljoin.ingest import compare_inputs, compare_source_axis, coverage, open_ranges, require, source_sample, source_totals
from reeljoin.playback import operate
from reeljoin.trials import bench, demo, fuzz, mask_review, playback_check, replay_receipts, significant, sizing, surface

from .contracts import discover


def issue(path, verb, data):
    require(data, ())
    if verb == 'healthz':
        return {'status': 'ok', 'service': 'reeljoin'}
    if verb == 'routes':
        return discover()
    if verb == 'reconciled':
        return reconciled(path, data['reader'])
    if verb == 'retry-check':
        return playback_check(path, data)
    if verb == 'surface':
        return surface(data)
    if verb == 'significant':
        return significant(data)
    if verb == 'open-ranges':
        return open_ranges(data)
    if verb == 'source-totals':
        return source_totals(data)
    if verb == 'damage':
        return damage(data['reel'], data['threshold'])
    if verb == 'range-cost':
        return range_cost(data['reel'], data['start'], data['end'])
    if verb == 'source-events':
        return source_events(path, data['reader'])
    if verb == 'source-sample':
        return source_sample(data['reel'], data['frames'])
    if verb == 'mask-review':
        return mask_review(data)
    if verb == 'replay-receipts':
        return replay_receipts(path, data)
    if verb == 'alternate-costs':
        return alternate_costs(data['reel'], data['start'], data['end'])
    if verb == 'coverage-delta':
        return compare_source_axis(data['before'], data['after'])
    if verb == 'file-delta':
        return file_delta(data['before'], data['after'])
    if verb == 'ledger':
        return ledger(path, data.get('after', 0), data.get('limit', 100))
    if verb == 'inventory':
        return inventory(path)
    if verb == 'provenance':
        return provenance(path, data['clip'])
    if verb == 'inspect':
        return coverage(data)
    if verb == 'input-delta':
        return compare_inputs(data['before'], data['after'])
    if verb == 'preview':
        return preview(data)
    if verb == 'evaluate':
        return examine(data['reel'], data['route'])
    if verb == 'export':
        cut = issue(path, 'artifact', {'reader': data['reader']})
        return publish_cut(cut, data['file'], path)
    if verb == 'verify':
        return review_cut(data['file'])
    if verb == 'bench':
        return bench(data)
    if verb == 'sizing':
        return sizing(data)
    if verb == 'fuzz':
        return fuzz(data)
    if verb == 'demo':
        return demo(path, data)
    return apply(path, lambda state: operate(state, verb, data), action=verb,
                 reader=data.get('reader'), clip=data.get('clip'))
