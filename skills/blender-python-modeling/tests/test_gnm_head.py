"""Host-side math regression tests. No GNM weights or network required."""
from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from gnm_head import optimize, parse_points, project, vector


class HeadTests(unittest.TestCase):
    def setUp(self):
        self.mean = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [1., 1., 0.]])
        self.xy = self.mean[:, :2] * [100., -100.] + [25., 150.]
        self.train = np.array([True, True, True, False])

    def test_holdout_does_not_move_camera(self):
        target = self.xy.copy()
        target[-1] += 100
        projected, camera = project(self.mean, target, self.train)
        np.testing.assert_allclose(projected, self.xy)
        np.testing.assert_allclose(camera, [100., 25., 150.])

    def test_iterative_and_bounded(self):
        basis = np.zeros((2, 4, 3))
        basis[0, 3, 0] = .2
        basis[1, 1, 1] = .1
        target = self.xy.copy()
        target[3, 0] += 15
        seed = np.array([.05, .08])
        for radius in [.12, 3.]:
            c, history = optimize(self.mean, basis, seed, target, .01, 30, radius)
            self.assertLessEqual(np.linalg.norm(c - seed), radius + 1e-6)
            self.assertLess(history[-1]['rms'], history[0]['rms'])
        self.assertLess(history[-1]['rms'], .01)

    def test_reject_bad_inputs(self):
        rows = {str(i): [i, *self.xy[i], 'fit' if i < 3 else 'check'] for i in range(4)}
        parse_points(rows, 4)
        rows['3'][0] = 0
        with self.assertRaises(ValueError):
            parse_points(rows, 4)
        with self.assertRaises(ValueError):
            vector([float('nan')], (1,))
        with self.assertRaises(ValueError):
            project(self.mean * 0, self.xy, self.train)


if __name__ == '__main__':
    unittest.main()
