from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from gnm_npc import Identity, deform


class IdentityTests(unittest.TestCase):
    frame = dict(floor=-0.5, stature=1, eye=0.4)
    points = np.array(
        [
            [0.05, 0.01, -0.5],
            [0.09, -0.05, 0.12],
            [0.08, 0.0, 0.27],
            [0.04, -0.05, 0.36],
            [0.02, -0.06, 0.40],
        ]
    )

    def test_default(self):
        np.testing.assert_allclose(
            deform(self.points, Identity(), **self.frame), self.points
        )

    def test_parameters_and_seam(self):
        q = Identity(height=1.12, shoulders=1.2, waist=0.8, jaw=0.8, stoop=0.04)
        mapped = deform(self.points, q, **self.frame)
        self.assertEqual(mapped[0, 2], -0.5)
        self.assertLess(mapped[1, 0], 0.09)
        self.assertGreater(mapped[2, 0], 0.08)
        self.assertLess(mapped[3, 0], 0.04)
        self.assertLess(mapped[4, 1], -0.06)
        self.assertAlmostEqual(mapped[4, 2], 0.52)
        poses = np.tile(self.points, (25, 1, 1))
        poses[1:, 4, 2] += 0.002
        result = deform(poses, q, **self.frame)
        self.assertEqual(result.shape, poses.shape)
        np.testing.assert_allclose(result[:, :4], np.tile(mapped[:4], (25, 1, 1)))
        self.assertTrue((result[1:, 4, 2] > result[0, 4, 2]).all())

    def test_limits(self):
        for params in (
            dict(waist=0),
            dict(face=np.nan),
            dict(stoop=-0.1),
            dict(depth=True),
        ):
            with self.assertRaises(ValueError):
                Identity(**params)
        with self.assertRaises(ValueError):
            deform(self.points, Identity(), floor=0, stature=0, eye=0.3)
