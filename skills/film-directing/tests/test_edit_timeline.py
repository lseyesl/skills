from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_edit_timeline import check


class Timing(unittest.TestCase):
    def setUp(self):
        self.shot = dict(id='S', screen=[0, 4], source=[0, '1/2', 1, 1], take='A', clip='a', events=['look','give'])
        self.plan = dict(fps=24, total_frames=4, shots=[self.shot], events=[
            dict(id='look', window=[0,1], clip='a', minimum=2),
            dict(id='give', window=[1,2], clip='a', minimum=2, after=['look'])])

    def test_hold_and_fraction(self):
        report = check(self.plan)
        self.assertEqual(report['timing'], 'pass')
        self.assertEqual(report['events']['look']['total'], 2)
        self.assertEqual(report['visibility'], 'pending')
        self.assertEqual(report['readability'], 'pending')

    def test_undeclared(self):
        self.shot['events'] = []
        self.assertEqual(check(self.plan)['events']['give']['total'], 0)

    def test_cut(self):
        self.shot.update(screen=[0,3], source=[0,0,1])
        self.plan['shots'].append(dict(self.shot, id='T', screen=[3,4], source=[1]))
        self.assertEqual(check(self.plan)['timing'], 'revise')
        self.assertEqual(check(self.plan)['events']['give']['longest'], 1)

    def test_reveal(self):
        self.shot['source'].reverse()
        self.assertIn('early reveal', str(check(self.plan)['issues']))

    def test_bad_inputs(self):
        for key in ('shots','events'):
            with self.assertRaises(ValueError):
                check(dict(self.plan, **{key:self.plan[key]*2}))
        for change in (dict(take='black'), dict(screen=[1,5]), dict(clip='wrong'), dict(source=[]), dict(events=['missing'])):
            with self.assertRaises(ValueError):
                check(dict(self.plan, shots=[dict(self.shot, **change)]))


if __name__ == '__main__':
    unittest.main()
