from pathlib import Path
import json


def reel(scores=((0,8),(0,8),(8,0),(8,0),(8,0),(8,0)), revision='scan-one', clip='matinee', dwell=2, fee=1):
    frames = [{'frame':idx, 'scores':{'A':a,'B':b},
               'assets':{cam:f'{revision}-{cam}-{idx}' for cam in ('A','B')}}
              for idx,(a,b) in enumerate(scores,1)]
    return {'clip':clip,'revision':revision,'dwell':dwell,'fee':fee,'shards':[frames]}


def start(desk, source=None, reader='reader'):
    source = reel() if source is None else source
    desk('publish', source)
    desk('begin', {'clip':source['clip'],'revision':source['revision'],'reader':reader})
    return source


def finish(desk, length=6, reader='reader'):
    for frame in range(1,length+1):
        desk('deliver',{'reader':reader,'token':f'frame-{frame}'})
    return desk('finish',{'reader':reader})


def save(path, body):
    Path(path).write_text(json.dumps(body),encoding='utf-8')
    return str(path)
