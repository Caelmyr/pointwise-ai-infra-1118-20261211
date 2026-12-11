from copy import deepcopy
import unittest

from reeljoin.playback import operate
from fixtures import finish, reel, start


class TestPlayback(unittest.TestCase):
    def setUp(self):
        self.state={'clips':{},'readers':{}}
        self.source=start(self.command)

    def command(self, action, item):
        return operate(self.state,action,item)

    def deliver(self,index):
        return self.command('deliver',{'reader':'reader','token':f'frame-{index}'})

    def test_normal_path_finishes_real_assets(self):
        artifact=finish(self.command)
        self.assertEqual([row['camera'] for row in artifact['frames']],list('AABBBB'))
        self.assertEqual(artifact['total'],1)
        self.assertEqual(self.command('artifact',{'reader':'reader'}),artifact)
        self.assertEqual(self.command('manifest',{'reader':'reader'})['shots'][1]['assets'],
                         [f'scan-one-B-{i}' for i in range(3,7)])
        self.assertEqual(self.command('status',{'reader':'reader'})['remaining'],0)
        self.assertEqual(self.deliver(6),artifact['frames'][-1])

    def test_ordered_replay_does_not_advance_cursor(self):
        first=self.deliver(1)
        second=self.deliver(2)
        self.assertEqual(first,self.deliver(1))
        self.assertEqual(self.command('status',{'reader':'reader'})['cursor'],2)
        history=self.command('history',{'reader':'reader','after':1,'limit':1})
        self.assertEqual(history,{'receipts':[second],'cursor':2,'more':False})
        self.assertEqual(self.command('receipt',{'reader':'reader','token':'frame-1'}),first)
        self.assertEqual(self.deliver(3)['frame'],3)

    def test_old_material_after_legal_unconsumed_adoption(self):
        scores=((0,8),(0,8),(8,0),(8,0),(8,0),(8,0))
        newer=reel(scores,revision='same-path')
        self.command('publish',newer)
        first=self.deliver(1)
        token={'reader':'reader','token':'frame-1'}
        old=self.command('download',token)
        self.command('adopt',{'reader':'reader','revision':'same-path'})
        self.assertEqual(self.deliver(1),first)
        self.assertEqual(self.command('download',token),old)
        self.assertEqual(old['material']['identity'],'scan-one-A-1')
        self.assertEqual(self.deliver(2)['asset'],'same-path-A-2')
        assets=self.command('asset-range',{'reader':'reader','start':1,'end':2})
        self.assertEqual([row['material']['source_edition'] for row in assets['materials']],['scan-one','same-path'])

    def test_never_finish_incomplete_cut(self):
        with self.assertRaisesRegex(ValueError,'undelivered'):
            self.command('finish',{'reader':'reader'})
        with self.assertRaisesRegex(ValueError,'not exported'):
            self.command('artifact',{'reader':'reader'})
        self.assertEqual(self.deliver(1)['frame'],1)
        self.assertEqual(self.command('status',{'reader':'reader'})['remaining'],5)

    def test_published_next_is_distinct_from_actual_physical_state(self):
        for i in (1,2,3): self.deliver(i)
        self.command('publish',reel(((8,0),(8,0),(8,0),(0,7),(0,7),(0,7)),revision='correction'))
        info=self.command('next-frame',{'reader':'reader','revision':'correction'})
        self.assertEqual((info['cursor'],info['past_dwell'],info['active_camera']),(3,1,'B'))
        self.assertEqual(info['sources'][0],{'camera':'A','penalty':0,'immediate_cut_permitted':False,
                                             'available':True,'published_choice':True})
        self.assertEqual(self.command('status',{'reader':'reader'})['revision'],'scan-one')
        self.assertEqual(self.deliver(4)['camera'],'B')

    def test_split_seams_share_the_global_axis_plan(self):
        # examples/seams.json material: the old per-shard optimizer picked A for
        # the singleton first shard and BB for the second, stitching the illegal
        # sequence ABB (A ran only one frame before a dwell-2 switch).  Planning
        # the whole axis yields the same legal BBB cut as the whole package.
        frames=reel(((0,2),(10,0),(10,0)),clip='divided',revision='initial')
        one=frames['shards'][0]
        frames['shards']=[one[:1],one[1:]]
        start(self.command,frames,reader='second')
        plan=self.command('plan',{'clip':'divided','revision':'initial'})
        self.assertEqual(plan['route'],list('BBB'))
        self.assertEqual(plan['cost'],2)
        self.assertEqual(plan['review']['total'],2)
        for index in range(1,4):
            receipt=self.command('deliver',{'reader':'second','token':f'seam-{index}'})
            self.assertEqual((receipt['frame'],receipt['camera']),(index,'B'))
        cut=self.command('finish',{'reader':'second'})
        self.assertEqual([row['camera'] for row in cut['frames']],list('BBB'))
        self.assertEqual(cut['total'],2)
        self.assertEqual(cut['transitions'],[])

    def test_delivery_guard_rejects_illegal_route_without_issuing(self):
        # Defense in depth: even if a session's stored route were physically
        # impossible from its real head, delivery must fail before mutating the
        # reader or writing a receipt.
        from reeljoin.editions import edition
        from reeljoin.playback.delivery import load_frame
        item=edition(reel(((0,2),(10,0),(10,0)),clip='divided'))
        reader={'camera':'A','length':1,'route':['B','B','B'],'receipts':{}}
        before=deepcopy(reader)
        with self.assertRaisesRegex(ValueError,'physical cut'):
            load_frame(reader,item,'illegal-token',1)
        self.assertEqual(reader,before)
        self.assertEqual(reader['receipts'],{})

    def test_edition_index_counts_source_provenance(self):
        self.deliver(1)
        self.deliver(2)
        index=self.command('receipt-index',{'reader':'reader'})
        self.assertEqual(index['issued_by_edition'],{'scan-one':{'first':1,'last':2,'count':2,'cameras':{'A':2}}})
        self.assertEqual(self.command('edition-files',{'clip':'matinee','revision':'scan-one'})['total'],1)
        self.assertEqual(len(self.command('list',{'clip':'matinee'})['editions']),1)
