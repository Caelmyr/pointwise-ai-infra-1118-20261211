from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from reeljoin.archive import apply, file_delta, inventory, ledger, provenance, publish_cut, reconciled, review_cut, source_events
from reeljoin.terminal.service import issue
from fixtures import finish, reel, start


class TestArchive(unittest.TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        self.db=self.root/'index.db'

    def desk(self,action,data):
        return issue(self.db,action,data)

    def test_receipt_checkpoint_synchronizes_separate_connections(self):
        source=start(self.desk)
        initial=self.desk('deliver',{'reader':'reader','token':'first'})
        self.assertEqual(issue(self.db,'deliver',{'reader':'reader','token':'first'}),initial)
        self.assertEqual(self.desk('status',{'reader':'reader'})['cursor'],1)
        view=ledger(self.db)
        self.assertEqual(view['delivered'],1)
        self.assertEqual([row['action'] for row in view['events']],['publish','begin','deliver'])
        self.assertEqual(view['events'][-1]['revision'],source['revision'])
        self.assertEqual(ledger(self.db,after=view['cursor'])['events'],[])

    def test_failed_write_does_not_publish_or_log(self):
        start(self.desk)
        before=inventory(self.db)

        def busted(state):
            del state['readers']['reader']
            raise ValueError('aborted desk transaction')

        with self.assertRaisesRegex(ValueError,'aborted'):
            apply(self.db,busted,action='deliver',reader='reader')
        self.assertEqual(inventory(self.db),before)
        self.assertEqual(ledger(self.db)['cursor'],2)
        self.assertEqual(reconciled(self.db,'reader')['unmatched'],[])

    def test_duplicate_delivery_serializes_across_writers(self):
        start(self.desk)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first,second=list(pool.map(lambda _:self.desk('deliver',{'reader':'reader','token':'first'}),range(2)))
        self.assertEqual(first,second)
        self.assertEqual(ledger(self.db)['delivered'],1)
        self.assertEqual(provenance(self.db,'matinee')['editions']['scan-one'],
                         {'issued':1,'readers':['reader'],'frames':[1]})

    def test_unknown_sqlite_schema_is_held(self):
        with sqlite3.connect(self.db) as conn:
            conn.execute('PRAGMA user_version=5')
        with self.assertRaisesRegex(ValueError,'unsupported'):
            inventory(self.db)
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone(),(5,))
            self.assertEqual(conn.execute('select count(*) from sqlite_master').fetchone(),(0,))

    def test_export_and_review_maintain_material_identity(self):
        start(self.desk)
        cut=finish(self.desk)
        target=self.root/'cut.json'
        summary=publish_cut(cut,target,self.db)
        self.assertEqual(summary['digest'],cut['digest'])
        self.assertEqual(review_cut(target)['shots'][0]['assets'],['scan-one-A-1','scan-one-A-2'])
        self.assertEqual(file_delta(target,target)['count'],0)
        with self.assertRaisesRegex(ValueError,'verified'):
            publish_cut(dict(cut,total=700),target,self.db)
        with self.assertRaisesRegex(ValueError,'overwrite'):
            publish_cut(cut,self.db,self.db)
        self.assertEqual(reconciled(self.db,'reader')['can_audit'],True)
        self.assertEqual(review_cut(target)['digest'],cut['digest'])
        self.assertEqual(list(self.root.glob('.cut-*')),[])

    def test_adoption_event_records_historical_consumed_prefix(self):
        start(self.desk)
        self.desk('deliver',{'reader':'reader','token':'first'})
        self.desk('publish',reel(revision='new-edition'))
        self.desk('adopt',{'reader':'reader','revision':'new-edition'})
        report=source_events(self.db,'reader')
        self.assertEqual(report['current'],'new-edition')
        self.assertEqual([row['action'] for row in report['switches']],['begin','adopt'])
        self.assertEqual([row['issued'] for row in report['switches']],[0,1])
        self.assertEqual(inventory(self.db)['readers'][0]['sources'],['scan-one'])

    def test_different_export_comparison_counts_changed_actual_files(self):
        start(self.desk)
        original=finish(self.desk)
        start(self.desk,reel(revision='updated'),reader='updated')
        revised=finish(self.desk,reader='updated')
        old,new=self.root/'one.json',self.root/'two.json'
        publish_cut(original,old,self.db)
        publish_cut(revised,new,self.db)
        report=file_delta(old,new)
        self.assertEqual(report['count'],6)
        self.assertEqual(report['saved_cost'],0)
        self.assertTrue(all(item['same_camera'] for item in report['changes']))
        self.assertEqual(report['changes'][0]['current'],'updated-A-1')
