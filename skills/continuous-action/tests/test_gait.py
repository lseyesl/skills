import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, 'Optional NumPy')
class Gait(unittest.TestCase):
    def test_motion(self):
        from gait_planner import plan, Morph
        for leg in (.9, .28):
            m = Morph(leg, leg*.12, leg*.08, (-leg*.09,-leg*.08), (leg*.13,-leg*.07))
            for kind in ('walk','run','jump'):
                p = plan(kind, m, 120, 24)
                self.assertGreater(np.ptp(p['body']['offset'][:,2]), 0)
                for side in 'lr':
                    foot = p['foot'][side]['ctrl']
                    self.assertEqual(foot.shape, (120,3))
                    self.assertTrue(np.isfinite(foot).all())
            with self.assertRaises(ValueError):
                plan('walk',m,120,24,dict(step_frames=-1))


if __name__ == '__main__':
    unittest.main()
