"""Track a reader's index and keep delivered material tied to its source edition."""
from reeljoin.editions import build_cut, catalogue, common_assets, compare, manifest, project_current, save, selections, shot_revisions

from .contracts import request
from .delivery import asset, compare_next, history, investigate, load_frame, receipt_index


def retarget(session, replacement):
    session['revision'] = replacement['revision']
    session['route'] = replacement['route'][:]


def operate(state, verb, data):
    data = request(verb, data)
    if verb == 'publish':
        return save(state, data)
    if verb == 'list':
        return catalogue(state, data['clip'])
    if verb == 'plan':
        return state['clips'][data['clip']][data['revision']]
    if verb in ('edition-delta', 'shared-assets'):
        records = state['clips'][data['clip']]
        report = common_assets if verb == 'shared-assets' else compare
        return report(records[data['old']], records[data['new']])
    if verb == 'edition-files':
        return selections(state['clips'][data['clip']][data['revision']])
    name = data['reader']
    sessions = state['readers']
    if verb == 'begin':
        if name in sessions:
            raise ValueError('reader already exists')
        item = state['clips'][data['clip']][data['revision']]
        sessions[name] = {'clip': data['clip'], 'revision': item['revision'], 'route': item['route'][:],
                          'receipts': {}, 'cut': None, 'camera': None, 'length': 0}
        return {'reader': name, 'clip': data['clip'], 'revision': item['revision'], 'frames': len(item['frames'])}
    reader = sessions[name]
    records = state['clips'][reader['clip']]
    current = records[reader['revision']]
    if verb == 'status':
        return {'revision': reader['revision'], 'cursor': len(reader['receipts']), 'clip': reader['clip'],
                'camera': reader['camera'], 'length': reader['length'], 'finished': reader['cut'] is not None,
                'remaining': len(current['frames']) - len(reader['receipts'])}
    if verb == 'receipt':
        return reader['receipts'][data['token']]
    if verb == 'receipt-index':
        return receipt_index(reader)
    if verb == 'history':
        return history(reader, data.get('after', 0), data.get('limit', 100))
    if verb == 'download':
        return asset(reader, records, data['token'])
    if verb == 'next-frame':
        return compare_next(reader, records[data.get('revision', reader['revision'])])
    if verb == 'asset-range':
        return investigate(reader, records, data.get('start'), data.get('end'))
    if verb in ('artifact', 'manifest', 'cut-review', 'revision-joins'):
        if reader['cut'] is None:
            raise ValueError('reader has not exported a cut')
        if verb == 'revision-joins':
            return shot_revisions(reader['cut'])
        if verb == 'cut-review':
            return project_current(reader['cut'], records[data['revision']])
        return manifest(reader['cut']) if verb == 'manifest' else reader['cut']
    if verb == 'deliver' and data['token'] in reader['receipts']:
        return reader['receipts'][data['token']]
    if reader['cut'] is not None:
        raise ValueError('cut is already complete')
    if verb == 'adopt':
        replacement = records[data['revision']]
        retarget(reader, replacement)
        return {'revision': reader['revision'], 'cursor': len(reader['receipts'])}
    position = len(reader['receipts'])
    if verb == 'deliver':
        return load_frame(reader, current, data['token'], position)
    if verb == 'finish':
        if position != len(current['frames']):
            raise ValueError('cut still has undelivered frames')
        reader['cut'] = build_cut(name, reader['clip'], list(reader['receipts'].values()), current['dwell'], current['fee'])
        return reader['cut']
    raise ValueError('unknown playback operation')
