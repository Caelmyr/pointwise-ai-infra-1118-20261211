"""A scored frame contains the same source overlay from each fixed camera."""
from dataclasses import dataclass
import re

CAMERAS = ('A', 'B')
MAX_FRAMES = 2048
MAX_DOCUMENT = 4 * 1024 * 1024
MAX_SCORE = 10 ** 15
LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,89}\Z')


def label(value, field):
    if not isinstance(value, str) or not LABEL.fullmatch(value):
        raise ValueError(f'{field} needs a nonempty identifier')
    return value


def bounded(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{field} must be an integer in [{low}, {high}]')
    return value


def require(value, fields):
    if not isinstance(value, dict) or not set(fields).issubset(value):
        raise ValueError('record must provide ' + ', '.join(fields))
    return value


@dataclass(frozen=True, slots=True)
class Frame:
    position: int
    scores: dict
    assets: dict

    @classmethod
    def read(cls, data):
        require(data, ('frame', 'scores', 'assets'))
        scores = require(data['scores'], CAMERAS)
        assets = require(data['assets'], CAMERAS)
        if set(scores) != set(CAMERAS) or set(assets) != set(CAMERAS):
            raise ValueError('only registered source cameras can appear in a frame')
        values = {}
        references = {}
        for camera in CAMERAS:
            value = scores[camera]
            values[camera] = None if value is None else bounded(value, 0, MAX_SCORE, 'frame penalty')
            reference = assets[camera]
            references[camera] = None if value is None and reference is None else label(reference, 'asset')
        return cls(bounded(data['frame'], 1, MAX_FRAMES, 'frame index'), values, references)

    def export(self):
        return {'frame': self.position, 'scores': self.scores, 'assets': self.assets}
