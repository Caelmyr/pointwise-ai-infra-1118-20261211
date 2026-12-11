from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from reeljoin.archive import inventory
from reeljoin.editions import verify_cut
from reeljoin.trials import bench, demo, fuzz, mask_review, playback_check, replay_receipts, significant, sizing, surface


class TestTrials(unittest.TestCase):
    def setUp(self):
        root=TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.db=Path(root.name)/'desk.db'
        self.args={'frames':12,'runs':4,'seed':721}

    def test_demo_issues_exact_real_artifact(self):
        first=demo(self.db,self.args)
        self.assertFalse(first['existing'])
        self.assertTrue(verify_cut(first['cut']))
        self.assertEqual(first['composed_cost'],first['cut']['total'])
        self.assertEqual(len(first['cut']['frames']),12)
        second=demo(self.db,self.args)
        self.assertEqual(second,{'existing':True,'cut':first['cut']})
        self.assertEqual(inventory(self.db)['cursor'],1)

    def test_bench_uses_measured_throughput_and_memory(self):
        view=bench(self.args)
        self.assertEqual((view['length'],view['runs']),(12,4))
        self.assertAlmostEqual(view['frames_per_second']*view['elapsed'],48)
        self.assertGreater(view['p95_ms'],0)
        self.assertLessEqual(view['p95_ms'],view['elapsed']*1000)
        self.assertGreater(view['peak_bytes'],0)

    def test_split_replay_retains_seed_and_positions(self):
        first=fuzz(self.args)
        self.assertEqual(first,fuzz(self.args))
        self.assertEqual([entry['seed'] for entry in first['details']],list(range(721,725)))
        self.assertEqual(first['affected'],sum(bool(entry['changed']) for entry in first['details']))
        # Global axis planning makes every legal shard reshape identical.
        self.assertEqual(first['affected'],0)
        self.assertTrue(all(not entry['changed'] for entry in first['details']))
        self.assertTrue(all(entry['cost_delta']==0 for entry in first['details']))
        self.assertTrue(all(not entry['illegal_switches'] for entry in first['details']))
        summary=significant(self.args)
        self.assertEqual(summary['sample_size'],4)
        self.assertEqual(summary['choice_changes'],sum(len(entry['changed']) for entry in first['details']))
        self.assertEqual(summary['seam_breaks'],0)

    def test_dropout_remains_masked(self):
        report=mask_review({'frames':14,'seed':61})
        self.assertEqual(report['masks'],[7,14])
        self.assertTrue(report['legal'])
        self.assertEqual(report['selections'],[{'frame':i,'camera':'A'} for i in (7,14)])

    def test_sizing_compares_whole_fixture_widths(self):
        profile=sizing({'frames':5,'runs':2,'seed':7})
        self.assertEqual(profile['small']['length'],5)
        self.assertEqual(profile['large']['length'],10)
        self.assertGreater(profile['memory_ratio'],0)
        self.assertGreater(profile['p95_ratio'],0)
        with self.assertRaisesRegex(ValueError,'room'):
            sizing({'frames':201})

    def test_retry_exercise_retrieves_persisted_frame(self):
        original=playback_check(self.db,self.args)
        self.assertEqual(playback_check(self.db,self.args),original)
        self.assertTrue(original['identical'])
        self.assertEqual(original['progress']['cursor'],1)
        self.assertEqual(original['material']['material']['frame'],1)
        self.assertEqual(inventory(self.db)['cursor'],1)

    def test_source_walk_accumulates_only_five_receipts(self):
        original=replay_receipts(self.db,self.args)
        self.assertEqual(original,replay_receipts(self.db,self.args))
        self.assertEqual([row['frame'] for row in original['delivered']],list(range(1,6)))
        self.assertEqual(original['state']['cursor'],5)
        self.assertEqual(original['state']['remaining'],7)
        self.assertEqual(inventory(self.db)['readers'][0]['issued_frames'],5)

    def test_fees_change_actual_cut_costs(self):
        curve=surface(self.args)['choices']
        self.assertEqual([row['fee'] for row in curve],[0,1,2,5,10,20])
        self.assertEqual(sorted(row['total'] for row in curve),[row['total'] for row in curve])
        for row in curve:
            self.assertEqual(row['total'],row['fee']*row['camera_changes']+row['frame_penalty'])
