import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from reeljoin.ingest import compare_inputs, compare_source_axis, coverage, decode, normalize_input, open_ranges, read, source_sample, source_totals
from fixtures import reel, save


class TestIngest(unittest.TestCase):
    def test_orders_shards_by_real_position(self):
        source = reel()
        pages = source['shards'][0]
        source['shards'] = [pages[3:][::-1], pages[:3][::-1]]
        result = normalize_input(source)
        self.assertEqual([[frame['frame'] for frame in page] for page in result['shards']], [[1,2,3],[4,5,6]])
        self.assertEqual(source['shards'][0][0]['frame'], 6)
        self.assertEqual(result['shards'][1][-1]['scores'], {'A':8,'B':0})
        self.assertEqual(result['clip'], 'matinee')

    def test_overlapping_gaps_and_empty_shards(self):
        source = reel()
        a,b,c,*tail = source['shards'][0]
        for groups, expected in (([[a,b],[b,c,*tail]],'overlapping'), ([[a,c],tail],'contiguous'),
                                  ([[a,b],tail],'without gaps'), ([[a],[]],'contain payload')):
            with self.subTest(expected=expected):
                with self.assertRaisesRegex(ValueError,expected):
                    normalize_input({**source,'shards':groups})
        self.assertEqual(len(normalize_input(source)['shards'][0]),6)

    def test_masked_values_preserve_original_slots(self):
        source = reel(((None,9),(None,None),(5,1),(3,None)))
        result = coverage(source)
        self.assertEqual(result['holes'], [2])
        self.assertEqual(result['length'],4)
        self.assertEqual(result['cameras']['A'],{'available':2,'masked':[1,2]})
        self.assertEqual(result['cameras']['B'],{'available':2,'masked':[2,4]})
        self.assertEqual(open_ranges(source)['ranges'],{'A':[{'from':3,'through':4}],
                                                        'B':[{'from':1,'through':1},{'from':3,'through':3}]})

    def test_non_integer_penalty_and_unknown_cameras(self):
        for penalty in [True, -1, 0.5, 10**15+1]:
            with self.subTest(penalty=penalty), self.assertRaisesRegex(ValueError,'frame penalty'):
                normalize_input(reel(((penalty,4),)))
        item = reel()
        item['shards'][0][0]['scores']['C'] = 1
        with self.assertRaisesRegex(ValueError,'registered'):
            normalize_input(item)
        with self.assertRaisesRegex(ValueError,'shot dwell'):
            normalize_input(reel(dwell=0))

    def test_transport_reads_files_and_rejects_repeating_keys(self):
        self.assertEqual(decode('{"a": 1}'), {'a': 1})
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            decode('{"scores":{"A": 2, "A": 1}}')
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / 'source.json'
            save(target,reel())
            self.assertEqual(read(target)['dwell'],2)
            target.write_bytes(b'\xff')
            with self.assertRaises(UnicodeDecodeError):
                read(target)

    def test_compare_mask_changes_without_relabeling_frames(self):
        old = reel(((5,None),(3,4),(None,7)))
        new = reel(((5,2),(None,4),(None,None),(1,7)),revision='new')
        change = compare_source_axis(old,new)
        self.assertEqual(change['length_change'],1)
        self.assertEqual(change['cameras']['A'],{'restored':[],'newly_masked':[2],
                                                'unchanged_masked':[3],'available_change':0})
        self.assertEqual(change['cameras']['B']['restored'],[1])
        self.assertEqual(change['cameras']['B']['newly_masked'],[3])
        self.assertEqual(compare_inputs(old,new)['added'],[4])

    def test_sampling_retains_requested_physical_order(self):
        source = reel(((None,2),(10,4),(20,0)))
        chosen = source_sample(source,[3,1])
        self.assertEqual([row['frame'] for row in chosen['frames']],[3,1])
        self.assertIsNone(chosen['frames'][1]['scores']['A'])
        with self.assertRaisesRegex(ValueError,'repeat'):
            source_sample(source,[1,1])
        totals = source_totals(source)
        self.assertEqual(totals['A'],{'known':2,'masked':1,'penalties':30,'peak':{'frame':3,'score':20}})
        self.assertEqual(totals['B']['penalties'],6)
