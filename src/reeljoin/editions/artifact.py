"""A portable cut contains delivered material, measured cost, and a stable digest."""
from hashlib import sha256
import json


def digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return sha256(raw).hexdigest()


def build_cut(name, clip, frames, dwell, fee):
    score = 0
    cameras = []
    transitions = []
    revisions = {}
    previous = None
    shot = 0
    for index, row in enumerate(frames, 1):
        if row['frame'] != index or row['camera'] not in ('A', 'B'):
            raise ValueError('cut frames must form the original sequential axis')
        if type(row['score']) is not int or row['score'] < 0 or not isinstance(row['token'], str):
            raise ValueError('invalid score or consumption identity')
        if row['camera'] != previous:
            if previous is not None:
                if shot < dwell:
                    raise ValueError('finished cut would contain an illegal camera change')
                transitions.append({'frame': index, 'from': previous, 'to': row['camera']})
            previous = row['camera']
            cameras.append(previous)
            shot = 0
        shot += 1
        score += row['score']
        revision = row['revision']
        revisions[revision] = revisions.get(revision, 0) + 1
    if len({row['token'] for row in frames}) != len(frames):
        raise ValueError('consumption identity repeated in finished cut')
    item = {'reader': name, 'clip': clip, 'frames': frames, 'segments': cameras, 'transitions': transitions,
            'dwell': dwell, 'fee': fee, 'revisions': revisions, 'penalty': score,
            'total': score + fee * len(transitions)}
    return {**item, 'digest': digest(item)}


def verify_cut(value):
    try:
        if not value['frames'] or type(value['dwell']) is not int or value['dwell'] <= 0:
            return False
        if type(value['fee']) is not int or value['fee'] < 0:
            return False
        return build_cut(value['reader'], value['clip'], value['frames'], value['dwell'], value['fee']) == value
    except (KeyError, ValueError, TypeError):
        return False


def manifest(cut):
    if not verify_cut(cut):
        raise ValueError('unverified delivered cut')
    shots = []
    for frame in cut['frames']:
        key = (frame['camera'], frame['revision'])
        if shots and (shots[-1]['camera'], shots[-1]['revision']) == key:
            shots[-1]['through'] = frame['frame']
            shots[-1]['assets'].append(frame['asset'])
        else:
            shots.append({'from': frame['frame'], 'through': frame['frame'], 'camera': key[0],
                          'revision': key[1], 'assets': [frame['asset']]})
    return {'clip': cut['clip'], 'reader': cut['reader'], 'digest': cut['digest'], 'shots': shots}
