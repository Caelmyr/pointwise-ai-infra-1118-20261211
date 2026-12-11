"""Integration checks for a portable cut and independent source investigation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from reeljoin.terminal.service import issue
from fixtures import reel, start, finish


class TestWorkflow(unittest.TestCase):
    def setUp(self):
        root=TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root=Path(root.name)
        self.db=self.root/'archive.sqlite3'

    def action(self, verb, **fields):
        return issue(self.db,verb,fields)

    def test_export_requires_completed_reel_and_is_portable(self):
        start(lambda verb, fields: issue(self.db,verb,fields))
        location=self.root/'deliverable.json'
        with self.assertRaisesRegex(ValueError,'not exported'):
            self.action('export',reader='reader',file=str(location))
        self.assertFalse(location.exists())
        cut=finish(lambda verb, fields: issue(self.db,verb,fields))
        saved=self.action('export',reader='reader',file=str(location))
        other=self.root/'another-workstation.db'
        manifest=issue(other,'verify',{'file':str(location)})
        self.assertFalse(other.exists())
        self.assertEqual(manifest['digest'],cut['digest'])
        self.assertEqual(saved['digest'],cut['digest'])
        self.assertEqual(manifest['shots'][1]['assets'][-1],cut['frames'][-1]['asset'])
        self.assertEqual(len(manifest['shots']),len(cut['segments']))
        self.assertEqual(saved['bytes'],len(location.read_bytes()))

    def test_data_availability_reports_original_ordinal_after_shard_reorder(self):
        original=reel(((0,1),(5,None),(None,9),(3,None),(1,2)))
        frames=original['shards'][0]
        shuffled={**original,'shards':[frames[3:][::-1],frames[:3][::-1]]}
        span=self.action('open-ranges',**shuffled)
        self.assertEqual(span['ranges']['A'],[{'from':1,'through':2},{'from':4,'through':5}])
        self.assertEqual(span['ranges']['B'],[{'from':1,'through':1},{'from':3,'through':3},{'from':5,'through':5}])
        checked=self.action('coverage-delta',before=original,after=shuffled)
        self.assertEqual(checked['length_change'],0)
        for camera in ('A','B'):
            self.assertEqual(checked['cameras'][camera]['restored'],[])
            self.assertEqual(checked['cameras'][camera]['newly_masked'],[])
            self.assertEqual(checked['cameras'][camera]['available_change'],0)
        self.assertEqual(checked['cameras']['B']['unchanged_masked'],[2,4])
        self.assertFalse(self.db.exists())

    def test_multiple_readers_have_private_consumed_prefixes(self):
        start(lambda verb, fields: issue(self.db,verb,fields))
        self.action('publish',**reel(revision='double'))
        self.action('begin',reader='observer',clip='matinee',revision='double')
        first=self.action('deliver',reader='reader',token='1')
        other=self.action('deliver',reader='observer',token='1')
        self.assertEqual(first['frame'],other['frame'])
        self.assertNotEqual(first['asset'],other['asset'])
        self.assertEqual(self.action('download',reader='reader',token='1')['delivery'],first)
        self.assertEqual(self.action('download',reader='observer',token='1')['delivery'],other)
        self.assertEqual(self.action('receipt',reader='reader',token='1'),first)
        self.assertEqual(self.action('deliver',reader='observer',token='2')['frame'],2)
        self.assertEqual(self.action('status',reader='reader')['cursor'],1)
        self.assertEqual(self.action('status',reader='observer')['cursor'],2)
        report=self.action('provenance',clip='matinee')['editions']
        self.assertEqual(report['scan-one'],{'issued':1,'readers':['reader'],'frames':[1]})
        self.assertEqual(report['double'],{'issued':2,'readers':['observer'],'frames':[1,2]})

    def test_historical_file_is_independent_of_later_scores(self):
        start(lambda verb, fields: issue(self.db,verb,fields))
        cut=finish(lambda verb, fields: issue(self.db,verb,fields))
        self.action('publish',**reel(((8,0),(8,0),(8,0),(0,7),(0,7),(0,7)),revision='new'))
        review=self.action('cut-review',reader='reader',revision='new')
        self.assertEqual(review['review']['total'],38)
        self.assertEqual(review['digest'],cut['digest'])
        self.assertEqual(self.action('artifact',reader='reader'),cut)
        self.assertEqual(review['material_by_edition']['scan-one']['reported'],0)
        self.assertEqual(review['material_by_edition']['scan-one']['rescored'],37)
        delta=self.action('edition-delta',clip='matinee',old='scan-one',new='new')
        self.assertEqual(delta['original_at_new_scores']['total'],38)
        self.assertEqual(delta['new']['total'],1)
        sources=self.action('source-events',reader='reader')
        self.assertEqual(len(sources['switches']),1)
        self.assertEqual(sources['current'],'scan-one')

    def test_public_assets_can_be_inspected_without_consuming_them(self):
        source=reel()
        start(lambda verb, fields: issue(self.db,verb,fields),source)
        before=self.action('status',reader='reader')
        files=self.action('edition-files',clip='matinee',revision='scan-one')
        self.assertEqual(files['assets'][4]['asset'],'scan-one-B-5')
        self.assertEqual(files['total'],1)
        self.assertTrue(files['legal'])
        self.assertEqual(self.action('history',reader='reader')['receipts'],[])
        self.assertEqual(self.action('status',reader='reader'),before)
        with self.assertRaises(KeyError):
            self.action('download',reader='reader',token='not-yet')
        self.assertEqual(self.action('ledger')['delivered'],0)
        self.assertEqual(self.action('deliver',reader='reader',token='new')['frame'],1)
        self.assertEqual(self.action('ledger')['delivered'],1)
