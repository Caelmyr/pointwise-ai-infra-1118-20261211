"""Advertise the operations that a local or remote archivist can request."""
from reeljoin.playback import READ, WRITE

LOCAL = ('export', 'verify', 'bench', 'fuzz', 'demo', 'sizing', 'retry-check', 'surface', 'significant', 'mask-review', 'replay-receipts', 'file-delta')
GET = tuple(sorted(set(READ) | {'healthz', 'routes', 'inventory', 'ledger', 'provenance', 'reconciled', 'source-events'}))
POST = tuple(sorted(set(WRITE) | {'inspect', 'input-delta', 'preview', 'evaluate', 'open-ranges', 'source-totals', 'damage', 'range-cost', 'alternate-costs', 'source-sample', 'coverage-delta'}))


def discover():
    return {method: ['/' + name for name in values] for method, values in (('GET', GET), ('POST', POST))}
