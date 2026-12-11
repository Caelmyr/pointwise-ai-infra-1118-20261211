from copy import deepcopy
import unittest

from reeljoin.editions import build_cut, catalogue, common_assets, compare, edition, manifest, project_current, same_axis, save, shot_revisions, verify_cut
from fixtures import reel


class TestEditions(unittest.TestCase):
    def setUp(self):
        self.old=edition(reel())
        self.new=edition(reel(((8,0),(8,0),(8,0),(0,7),(0,7),(0,7)),revision='updated'))
        self.frames=[{'token':f't{i}','frame':i,'camera':cam,'score':0,'revision':'scan-one' if i<4 else 'updated',
                      'asset':f'{cam}-{i}'} for i,cam in enumerate('AABBAA',1)]

    def test_revisions_are_immutable(self):
        state={'clips':{}}
        self.assertEqual(save(state,reel()),self.old)
        self.assertEqual(save(state,reel()),self.old)
        with self.assertRaisesRegex(ValueError,'different scores'):
            save(state,reel(((0,8),)*6))
        self.assertEqual(state['clips']['matinee']['scan-one'],self.old)
        self.assertTrue(same_axis(self.old,self.new))
        self.assertFalse(same_axis(self.old,edition(reel(dwell=1))))

    def test_requires_same_whole_source_axis(self):
        state={'clips':{}}
        save(state,reel())
        for source in (reel(((1,2),),revision='different'), reel(revision='different',fee=2)):
            with self.assertRaisesRegex(ValueError,'source axis'):
                save(state,source)
        self.assertEqual([row['revision'] for row in catalogue(state,'matinee')['editions']],['scan-one'])

    def test_compares_cost_at_the_same_new_penalties(self):
        result=compare(self.old,self.new)
        self.assertEqual(result['new']['total'],1)
        self.assertEqual(result['original_at_new_scores']['total'],38)
        self.assertEqual(len(result['changes']),5)
        self.assertEqual(result['changes'][0],{'frame':1,'old_camera':'A','new_camera':'B','old_score_in_new':8,'new_score':0})
        self.assertEqual(common_assets(self.old,self.new)['common'],[])

    def test_mixed_cut_signs_actual_frames_and_editions(self):
        cut=build_cut('editor','matinee',self.frames,2,1)
        self.assertTrue(verify_cut(cut))
        self.assertEqual(cut['revisions'],{'scan-one':3,'updated':3})
        self.assertEqual(cut['total'],2)
        self.assertEqual([row['frame'] for row in cut['transitions']],[3,5])
        self.assertEqual(len(manifest(cut)['shots']),4)
        self.assertEqual(shot_revisions(cut)['joins'][0], {'frame':4,'from':'scan-one','to':'updated',
                         'left_asset':'B-3','right_asset':'B-4','changes_camera':False})

    def test_cut_cannot_skip_axis_or_repeat_receipt(self):
        copies=deepcopy(self.frames)
        copies[1]['frame']=3
        with self.assertRaisesRegex(ValueError,'sequential'):
            build_cut('editor','matinee',copies,2,1)
        copies[1]={'frame':2,**{k:v for k,v in copies[0].items() if k!='frame'}}
        with self.assertRaisesRegex(ValueError,'repeated'):
            build_cut('editor','matinee',copies,2,1)
        copies[1]['camera']='B'
        with self.assertRaisesRegex(ValueError,'illegal'):
            build_cut('editor','matinee',copies,2,1)

    def test_altered_artifact_cannot_be_exported(self):
        valid=build_cut('editor','matinee',self.frames,2,1)
        bad=deepcopy(valid)
        bad['frames'][0]['asset']='not-delivered'
        self.assertFalse(verify_cut(bad))
        self.assertTrue(verify_cut(valid))
        with self.assertRaisesRegex(ValueError,'unverified'):
            manifest(bad)
        self.assertFalse(verify_cut({}))

    def test_review_rescores_without_rewriting_old_revision(self):
        cut=build_cut('editor','matinee',self.frames,2,1)
        result=project_current(cut,self.new)
        self.assertEqual(result['review']['frame_penalty'],23)
        self.assertEqual(result['material_by_edition']['scan-one']['rescored'],16)
        self.assertEqual(result['material_by_edition']['updated']['rescored'],7)
        self.assertEqual(result['digest'],cut['digest'])
        self.assertTrue(verify_cut(cut))
