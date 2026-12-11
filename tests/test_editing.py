from itertools import product
from random import Random
import unittest

from reeljoin.editing import advance, alternate_costs, damage, evaluate, examine, optimal, preview, range_cost
from fixtures import reel


class TestEditing(unittest.TestCase):
    def test_exact_complete_against_exhaustive_paths(self):
        random = Random(719)
        options = (None,0,1,2,3,10**15)
        for width in range(2,7):
            for dwell in (1,2,3):
                for _ in range(4):
                    scores=[(random.choice(options),random.choice(options)) for _ in range(width)]
                    frames=reel(scores,dwell=dwell)['shards'][0]
                    fee=random.choice(options[1:])
                    legal=[]
                    for path in product('AB',repeat=width):
                        found=evaluate(frames,path,dwell,fee)
                        if found['legal']:
                            legal.append((found['total'],path))
                    if legal:
                        self.assertEqual(optimal(frames,dwell,fee),min(legal))
                    else:
                        with self.assertRaisesRegex(ValueError,'no legal sequence'):
                            optimal(frames,dwell,fee)

    def test_entry_tracks_previous_real_dwell(self):
        frames=reel(((0,7),(0,7),(0,7)))['shards'][0]
        self.assertEqual(optimal(frames,2,1,('B',1)),(8,('B','A','A')))
        self.assertEqual(optimal(frames,2,1,('B',2)),(1,('A','A','A')))
        self.assertIsNone(advance(('B',1),'A',2))
        self.assertEqual(advance(('B',2),'B',2),('B',2))
        self.assertEqual(advance(('B',2),'A',2),('A',1))
        self.assertEqual(advance((None,0),'B',2),('B',1))

    def test_terminal_short_shot_is_valid(self):
        values=reel(((0,5),(0,5),(5,0)))
        first=preview(values)
        self.assertEqual(first['route'],list('AAB'))
        self.assertEqual(first['review']['tail'],{'camera':'B','length':1})
        self.assertEqual(first['cost'],1)
        self.assertEqual(first['review']['cut_count'],1)
        self.assertEqual(first['shots'][-1],{'camera':'B','first':3,'last':3,'frames':1})

    def test_ties_are_physical_camera_order(self):
        raw=reel(((0,0),(0,0),(0,0)),dwell=1,fee=0)
        for row in raw['shards'][0]:
            row['scores']=dict(reversed(list(row['scores'].items())))
        plan=preview(raw)
        self.assertEqual(plan['route'],['A']*3)
        self.assertEqual(plan['review']['total'],0)
        self.assertEqual(plan['review']['cut_count'],0)
        self.assertEqual(len(plan['shots']),1)

    def test_both_masked_is_impossible(self):
        frames=reel(((0,5),(None,None),(5,0)))['shards'][0]
        with self.assertRaisesRegex(ValueError,'frame 2'):
            optimal(frames,2,1)
        report=evaluate(frames,'AAA',2,1)
        self.assertFalse(report['legal'])
        self.assertEqual(report['issues'],[{'frame':2,'problem':'masked','camera':'A'}])
        self.assertEqual(report['frame_penalty'],5)

    def test_manual_review_catches_local_change(self):
        report=examine(reel(),list('ABBBBB'))
        self.assertEqual(report['issues'],[{'frame':2,'problem':'dwell','previous':'A','length':1,'camera':'B'}])
        self.assertEqual(report['total'],9)
        self.assertEqual(report['cut_count'],1)
        with self.assertRaisesRegex(ValueError,'each reviewed'):
            examine(reel(),['A'])
        with self.assertRaisesRegex(ValueError,'camera'):
            examine(reel(),list('ABCDEF'))

    def test_damage_and_extraction_use_original_indices(self):
        raw=reel(((0,10),(8,5),(3,None),(0,22),(0,19)),dwell=1)
        checked=damage(raw,2)
        self.assertEqual(checked['unavoidable'],[2,3])
        self.assertEqual(range_cost(raw,3,5)['shots'][0]['first'],3)
        comparison=alternate_costs(raw,2,4)
        self.assertEqual(comparison['single_camera']['B'],{'missing':1,'total':None})
        self.assertEqual(comparison['single_camera']['A']['total'],11)
        self.assertLessEqual(comparison['minimum_cost'],11)
