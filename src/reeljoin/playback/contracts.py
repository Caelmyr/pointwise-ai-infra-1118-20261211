"""Playback requests address an immutable edition or a cursor on it."""
from reeljoin.ingest import label, require

READ = ('list', 'plan', 'edition-delta', 'shared-assets', 'status', 'receipt', 'history', 'artifact', 'manifest', 'download', 'cut-review', 'next-frame', 'asset-range', 'edition-files', 'revision-joins', 'receipt-index')
WRITE = ('publish', 'begin', 'adopt', 'deliver', 'finish')


def request(verb, data):
    require(data, ())
    if verb != 'publish':
        if verb in ('plan', 'list', 'begin', 'edition-delta', 'shared-assets', 'edition-files'):
            label(data.get('clip'), 'clip')
        if verb not in ('plan', 'list', 'edition-delta', 'shared-assets', 'edition-files'):
            label(data.get('reader'), 'reader')
        if verb in ('begin', 'plan', 'adopt', 'edition-files', 'cut-review'):
            label(data.get('revision'), 'edition')
        if verb in ('edition-delta', 'shared-assets'):
            label(data.get('old'), 'prior edition')
            label(data.get('new'), 'revised edition')
        if verb in ('deliver', 'receipt', 'download'):
            label(data.get('token'), 'request identity')
    return data
