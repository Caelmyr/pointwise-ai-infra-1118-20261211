"""Targeted regressions for global shard planning and in-progress revision relay.

These tests drive the same real entries as the workstation: the shared
``issue`` dispatch over SQLite, the CLI as separate processes, and the HTTP
server.  The example documents under ``examples/`` are the exact archive
tickets named in the recovery walkthrough.
"""
import json
import os
import subprocess
import sys
import unittest
from http.client import HTTPConnection
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from threading import Thread

from reeljoin.editing import preview
from reeljoin.terminal.http import server
from reeljoin.terminal.service import issue

from fixtures import reel

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = REPO / 'examples'


def example(name):
    return json.loads((EXAMPLES / name).read_text(encoding='utf-8'))


class ExampleRelayTest(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.db = self.root / 'desk.sqlite3'

    def desk(self, verb, **fields):
        return issue(self.db, verb, fields)

    def publish_example(self, name):
        return self.desk('publish', **example(name))

    def deliver(self, reader, token):
        return self.desk('deliver', reader=reader, token=token)

    def finish(self, reader):
        return self.desk('finish', reader=reader)

    def export_cut(self, reader, name):
        target = self.root / name
        saved = self.desk('export', reader=reader, file=str(target))
        verified = issue(self.root / 'verify-other.db', 'verify', {'file': str(target)})
        self.assertEqual(verified['digest'], saved['digest'])
        return target, verified


class TestShardAxisInvariance(unittest.TestCase):
    def test_seams_split_and_whole_package_choose_same_first_frame_and_cut(self):
        split = preview(example('seams.json'))
        seams = example('seams.json')
        whole = {**seams, 'shards': [[frame for shard in seams['shards'] for frame in shard]]}
        packed = preview(whole)
        self.assertEqual(split['route'], ['B', 'B', 'B'])
        self.assertEqual(packed['route'], split['route'])
        self.assertEqual(split['cost'], packed['cost'], 2)
        self.assertEqual(split['review']['total'], packed['review']['total'], 2)
        self.assertTrue(split['review']['legal'])
        # The first physical frame is delivered from camera B, not the
        # singleton first shard's locally cheapest A.
        self.assertEqual(split['route'][0], 'B')

    def test_partition_and_arrival_order_do_not_change_plan(self):
        random = Random(20261211)
        for seed in range(12):
            # Integer-only scores keep every axis feasible (staying on one
            # camera is always legal); None-mask infeasibility is covered
            # separately below.
            source = reel(tuple((random.choice((0, 1, 7, 10)),
                                 random.choice((0, 1, 3, 8, 10))) for _ in range(10)),
                          dwell=random.choice((1, 2, 3)), fee=random.choice((0, 1, 4)),
                          revision=f'axis-{seed}')
            whole = preview(source)
            frames = source['shards'][0]
            groups = []
            cursor = 0
            while cursor < len(frames):
                width = random.randrange(1, 4)
                groups.append(frames[cursor:cursor + width])
                cursor += width
            # Shuffle payload order inside shards and shard arrival order.
            for group in groups:
                random.shuffle(group)
            random.shuffle(groups)
            reshaped = {**source, 'shards': groups}
            split = preview(reshaped)
            self.assertEqual(split['route'], whole['route'], f'seed {seed} route differs')
            self.assertEqual(split['cost'], whole['cost'], f'seed {seed} cost differs')
            self.assertEqual(split['review']['total'], whole['review']['total'])

    def test_impossible_axis_is_not_published_as_legal(self):
        bad = reel(((0, 0), (0, 0)), dwell=2, fee=1, revision='gap-axis')
        bad['shards'][0][1]['scores'] = {'A': None, 'B': None}
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / 'no-cut.db'
            with self.assertRaisesRegex(ValueError, 'frame 2'):
                issue(db, 'publish', bad)
            inventory = issue(db, 'inventory', {})
            self.assertEqual(inventory['catalogue'], {})
            self.assertEqual(issue(db, 'ledger', {})['events'], [])


class TestOriginalRescoredRelay(ExampleRelayTest):
    """examples/original.json prefix of three frames, then rescored scan."""

    def setUp(self):
        super().setUp()
        self.publish_example('original.json')
        self.desk('begin', clip='concert', revision='original', reader='booth')
        self.take1 = self.deliver('booth', 'take-1')
        self.take2 = self.deliver('booth', 'take-2')
        self.take3 = self.deliver('booth', 'take-3')

    def test_delivered_prefix_is_original_AAB(self):
        self.assertEqual(
            [(r['frame'], r['camera'], r['revision'], r['asset'])
             for r in (self.take1, self.take2, self.take3)],
            [(1, 'A', 'original', 'original-A-1'),
             (2, 'A', 'original', 'original-A-2'),
             (3, 'B', 'original', 'original-B-3')])
        status = self.desk('status', reader='booth')
        self.assertEqual((status['cursor'], status['revision'], status['camera'], status['length']),
                         (3, 'original', 'B', 1))

    def test_extra_cut_tradeoff_is_reported_and_old_session_kept(self):
        self.publish_example('rescored.json')
        plan = self.desk('adopt', reader='booth', revision='rescored')
        comp = plan['comparison']
        # The mandated condition is cheaper AND no extra actual cut.  Here the
        # safe new tail BAA costs 8 (one cut) versus BBB priced at new scores
        # at 21 (zero cuts): cheaper but cut-increasing, so the conservative
        # policy declines and the committed original session stays runnable.
        self.assertFalse(plan['adopted'])
        self.assertEqual(plan['decision'], 'rejected-extra-cuts')
        self.assertEqual(comp['committed']['route'], ['B', 'B', 'B'])
        self.assertEqual((comp['committed']['total'], comp['committed']['cut_count']), (21, 0))
        self.assertEqual(comp['candidate']['route'], ['B', 'A', 'A'])
        self.assertEqual((comp['candidate']['total'], comp['candidate']['cut_count']), (8, 1))
        self.assertEqual(comp['condition'],
                         {'cheaper': True, 'cuts_not_increased': False,
                          'committed_legal_at_new_scores': True,
                          'strictly_improves_without_extra_cuts': False})
        self.assertEqual(self.desk('status', reader='booth')['revision'], 'original')
        # The refused attempt writes no adoption event.
        events = self.desk('source-events', reader='booth')['switches']
        self.assertEqual([row['action'] for row in events], ['begin'])

    def test_original_commitment_completes_and_exports(self):
        self.publish_example('rescored.json')
        self.desk('adopt', reader='booth', revision='rescored')  # conservative refusal
        for token, camera, asset in (('take-4', 'B', 'original-B-4'),
                                      ('take-5', 'B', 'original-B-5'),
                                      ('take-6', 'B', 'original-B-6')):
            receipt = self.deliver('booth', token)
            self.assertEqual((receipt['camera'], receipt['asset'], receipt['revision']),
                             (camera, asset, 'original'))
        cut = self.finish('booth')
        self.assertEqual([f['camera'] for f in cut['frames']], list('AABBBB'))
        self.assertEqual(cut['total'], 1)
        self.assertEqual([t['frame'] for t in cut['transitions']], [3])
        self.assertEqual(cut['revisions'], {'original': 6})
        _target, manifest = self.export_cut('booth', 'original-commitment.json')
        self.assertEqual([(s['camera'], s['revision']) for s in manifest['shots']],
                         [('A', 'original'), ('B', 'original')])
        # The later scan audits the frozen cut but never rewrites it.
        review = self.desk('cut-review', reader='booth', revision='rescored')
        self.assertEqual(review['review']['total'], 38)
        self.assertEqual(review['digest'], cut['digest'])


class TestCameraGapIndependentLedger(ExampleRelayTest):
    """camera-gap.json blocks the prefix relay but a fresh session consumes it."""

    def setUp(self):
        super().setUp()
        self.publish_example('original.json')
        self.desk('begin', clip='concert', revision='original', reader='gap-booth')
        for token in ('g1', 'g2', 'g3'):
            self.deliver('gap-booth', token)
        self.publish_example('camera-gap.json')

    def test_gapped_rescan_cannot_be_safely_adopted_from_prefix(self):
        plan = self.desk('adopt', reader='gap-booth', revision='rescored')
        self.assertFalse(plan['adopted'])
        self.assertEqual(plan['decision'], 'rejected-no-legal-continuation')
        self.assertIn('frame 4', plan['comparison']['blocked_reason'])
        # Old session is untouched and still issues the available original B.
        self.assertEqual(self.desk('status', reader='gap-booth')['revision'], 'original')
        receipt = self.deliver('gap-booth', 'g4')
        self.assertEqual((receipt['frame'], receipt['camera'], receipt['asset'], receipt['score']),
                         (4, 'B', 'original-B-4', 0))
        for token in ('g5', 'g6'):
            self.deliver('gap-booth', token)
        cut = self.finish('gap-booth')
        self.assertEqual([f['camera'] for f in cut['frames']], list('AABBBB'))
        self.assertEqual(cut['total'], 1)

    def test_fresh_session_consumes_gapped_new_version(self):
        self.desk('begin', clip='concert', revision='rescored', reader='gap-fresh')
        receipts = [self.deliver('gap-fresh', f'h{i}') for i in range(1, 7)]
        self.assertEqual([r['camera'] for r in receipts], list('BBBAAA'))
        self.assertEqual((receipts[3]['camera'], receipts[3]['asset'], receipts[3]['score']),
                         ('A', 'rescored-A-4', 0))
        cut = self.finish('gap-fresh')
        self.assertEqual([t['frame'] for t in cut['transitions']], [4])
        self.assertEqual(cut['total'], 1)
        target, manifest = self.export_cut('gap-fresh', 'gap-fresh.json')
        self.assertEqual([(s['camera'], s['from'], s['through']) for s in manifest['shots']],
                         [('B', 1, 3), ('A', 4, 6)])
        self.assertEqual(manifest['shots'][1]['assets'],
                         ['rescored-A-4', 'rescored-A-5', 'rescored-A-6'])
        provenance = self.desk('provenance', clip='concert')['editions']
        # setUp already issued the original reader's first three frames; the
        # fresh reader issued all six frames of the gapped rescored edition.
        self.assertEqual(provenance['original']['issued'], 3)
        self.assertEqual(provenance['rescored']['issued'], 6)


class TestLateCutAdoption(ExampleRelayTest):
    """original-late-cut.json -> rescored: cheaper suffix with no extra cut."""

    def setUp(self):
        super().setUp()
        self.publish_example('original-late-cut.json')
        plan = self.desk('plan', clip='concert', revision='original')
        self.assertEqual(plan['route'], list('AABBBA'))
        self.desk('begin', clip='concert', revision='original', reader='late-booth')
        for token in ('l1', 'l2', 'l3'):
            self.deliver('late-booth', token)
        self.publish_example('rescored.json')
        self.plan = self.desk('adopt', reader='late-booth', revision='rescored')

    def test_mandatory_cut_neutral_adoption_takes_effect(self):
        comp = self.plan['comparison']
        self.assertTrue(self.plan['adopted'])
        self.assertEqual(self.plan['decision'], 'adopted-improved')
        self.assertEqual(self.plan['revision'], 'rescored')
        self.assertEqual(comp['committed']['route'], ['B', 'B', 'A'])
        self.assertEqual((comp['committed']['total'], comp['committed']['cut_count']), (15, 1))
        self.assertEqual(comp['candidate']['route'], ['B', 'A', 'A'])
        self.assertEqual((comp['candidate']['total'], comp['candidate']['cut_count']), (8, 1))
        self.assertTrue(comp['condition']['strictly_improves_without_extra_cuts'])
        self.assertEqual((comp['cost_delta'], comp['cut_delta']), (7, 0))
        status = self.desk('status', reader='late-booth')
        self.assertEqual((status['revision'], status['cursor'], status['camera'], status['length']),
                         ('rescored', 3, 'B', 1))
        nxt = self.desk('next-frame', reader='late-booth')
        self.assertEqual(nxt['next'], 4)
        self.assertTrue(nxt['sources'][1]['published_choice'])  # B is the installed relay choice
        self.assertFalse(nxt['sources'][0]['immediate_cut_permitted'])  # A would cut the short B shot

    def test_delivered_mixed_cut_keeps_prefix_and_measures_damage_and_cuts(self):
        tail = [self.deliver('late-booth', f'l{i}') for i in range(4, 7)]
        self.assertEqual(
            [(r['frame'], r['camera'], r['revision'], r['asset'], r['score']) for r in tail],
            [(4, 'B', 'rescored', 'rescored-B-4', 7),
             (5, 'A', 'rescored', 'rescored-A-5', 0),
             (6, 'A', 'rescored', 'rescored-A-6', 0)])
        history = self.desk('history', reader='late-booth', after=0, limit=100)['receipts']
        self.assertEqual([(r['frame'], r['camera'], r['revision']) for r in history],
                         [(1, 'A', 'original'), (2, 'A', 'original'), (3, 'B', 'original'),
                          (4, 'B', 'rescored'), (5, 'A', 'rescored'), (6, 'A', 'rescored')])
        cut = self.finish('late-booth')
        self.assertEqual([f['camera'] for f in cut['frames']], list('AABBAA'))
        self.assertEqual([t['frame'] for t in cut['transitions']], [3, 5])
        self.assertEqual((cut['penalty'], cut['total'], cut['fee']), (7, 9, 1))
        self.assertEqual(cut['revisions'], {'original': 3, 'rescored': 3})
        _target, manifest = self.export_cut('late-booth', 'late-mixed.json')
        self.assertEqual([(s['from'], s['through'], s['camera'], s['revision']) for s in manifest['shots']],
                         [(1, 2, 'A', 'original'), (3, 3, 'B', 'original'),
                          (4, 4, 'B', 'rescored'), (5, 6, 'A', 'rescored')])
        joins = self.desk('revision-joins', reader='late-booth')['joins']
        self.assertEqual(joins, [{'frame': 4, 'from': 'original', 'to': 'rescored',
                                  'left_asset': 'original-B-3', 'right_asset': 'rescored-B-4',
                                  'changes_camera': False}])
        events = self.desk('source-events', reader='late-booth')['switches']
        self.assertEqual([(e['action'], e['issued'], e['edition']) for e in events],
                         [('begin', 0, 'original'), ('adopt', 3, 'rescored')])


class TestCrossProcessTokenRetry(unittest.TestCase):
    """A successful token retried from another process returns the same material."""

    def test_retry_in_fresh_process_does_not_advance(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / 'cross.db'
            env = {**os.environ, 'PYTHONPATH': str(REPO / 'src'), 'PYTHONDONTWRITEBYTECODE': '1'}

            def run(args):
                proc = subprocess.run([sys.executable, '-m', 'reeljoin', '--db', str(db), *args],
                                      cwd=str(root), env=env, text=True, capture_output=True, timeout=30)
                self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
                return json.loads(proc.stdout)

            run(['publish', '@' + str(EXAMPLES / 'original.json')])
            run(['begin', json.dumps({'clip': 'concert', 'revision': 'original', 'reader': 'x'})])
            first = run(['deliver', json.dumps({'reader': 'x', 'token': 'take-1'})])
            retry = run(['deliver', json.dumps({'reader': 'x', 'token': 'take-1'})])
            self.assertEqual(retry, first)
            material = run(['download', json.dumps({'reader': 'x', 'token': 'take-1'})])
            self.assertEqual(material['material']['identity'], 'original-A-1')
            status = run(['status', json.dumps({'reader': 'x'})])
            self.assertEqual(status['cursor'], 1)
            ledger = run(['ledger', '{}'])
            self.assertEqual(ledger['delivered'], 1)
            self.assertEqual([e['action'] for e in ledger['events'] if e['action'] == 'deliver'], ['deliver'])


class TestHttpRelay(unittest.TestCase):
    def test_relay_and_delivery_over_http_share_sqlite(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / 'http.db'
            with server(db, '127.0.0.1', 0) as desk:
                thread = Thread(target=desk.serve_forever, kwargs={'poll_interval': 0.005}, daemon=True)
                thread.start()
                peer = HTTPConnection('127.0.0.1', desk.server_port, timeout=5)

                def call(method, route, body=None):
                    data = json.dumps(body).encode() if body is not None else None
                    headers = {'Content-Type': 'application/json'} if data else {}
                    peer.request(method, route, body=data, headers=headers)
                    response = peer.getresponse()
                    value = json.loads(response.read())
                    self.assertEqual(response.status, 200, value)
                    return value

                try:
                    call('POST', '/publish', example('original-late-cut.json'))
                    call('POST', '/publish', example('rescored.json'))
                    call('POST', '/begin', {'clip': 'concert', 'revision': 'original', 'reader': 'http'})
                    for i in range(1, 4):
                        call('POST', '/deliver', {'reader': 'http', 'token': f'h{i}'})
                    plan = call('POST', '/adopt', {'reader': 'http', 'revision': 'rescored'})
                    self.assertTrue(plan['adopted'])
                    self.assertEqual(plan['comparison']['candidate']['route'], ['B', 'A', 'A'])
                    for i in range(4, 7):
                        receipt = call('POST', '/deliver', {'reader': 'http', 'token': f'h{i}'})
                        self.assertEqual(receipt['revision'], 'rescored')
                    cut = call('POST', '/finish', {'reader': 'http'})
                    self.assertEqual([f['camera'] for f in cut['frames']], list('AABBAA'))
                    self.assertEqual(cut['total'], 9)
                    inventory = call('GET', '/inventory')
                    reader = next(r for r in inventory['readers'] if r['reader'] == 'http')
                    self.assertEqual(reader['sources'], ['original', 'rescored'])
                finally:
                    peer.close()
                    desk.shutdown()
                    thread.join(timeout=2)

    def test_http_extra_cut_refusal_is_a_report_and_session_continues(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / 'http-refuse.db'
            with server(db, '127.0.0.1', 0) as desk:
                thread = Thread(target=desk.serve_forever, kwargs={'poll_interval': 0.005}, daemon=True)
                thread.start()
                peer = HTTPConnection('127.0.0.1', desk.server_port, timeout=5)

                def call(method, route, body=None):
                    data = json.dumps(body).encode() if body is not None else None
                    headers = {'Content-Type': 'application/json'} if data else {}
                    peer.request(method, route, body=data, headers=headers)
                    response = peer.getresponse()
                    value = json.loads(response.read())
                    self.assertEqual(response.status, 200, value)
                    return value

                try:
                    call('POST', '/publish', example('original.json'))
                    call('POST', '/publish', example('rescored.json'))
                    call('POST', '/begin', {'clip': 'concert', 'revision': 'original', 'reader': 'http-r'})
                    for i in range(1, 4):
                        call('POST', '/deliver', {'reader': 'http-r', 'token': f'r{i}'})
                    plan = call('POST', '/adopt', {'reader': 'http-r', 'revision': 'rescored'})
                    self.assertFalse(plan['adopted'])
                    self.assertEqual(plan['decision'], 'rejected-extra-cuts')
                    status = call('GET', '/status?reader=http-r')
                    self.assertEqual((status['revision'], status['cursor']), ('original', 3))
                    # The old session remains fully deliverable over HTTP.
                    for i, camera in ((4, 'B'), (5, 'B'), (6, 'B')):
                        receipt = call('POST', '/deliver', {'reader': 'http-r', 'token': f'r{i}'})
                        self.assertEqual((receipt['camera'], receipt['revision']), (camera, 'original'))
                    cut = call('POST', '/finish', {'reader': 'http-r'})
                    self.assertEqual([f['camera'] for f in cut['frames']], list('AABBBB'))
                    self.assertEqual(cut['total'], 1)
                finally:
                    peer.close()
                    desk.shutdown()
                    thread.join(timeout=2)


if __name__ == '__main__':
    unittest.main()
