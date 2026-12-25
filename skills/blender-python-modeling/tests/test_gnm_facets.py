from pathlib import Path
import os
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from gnm_facets import corner_uv, reduce_faces


class FacetTests(unittest.TestCase):
    def setUp(self):
        self.v = np.array([[x, y, 0.0] for y in range(8) for x in range(8)])
        self.q = np.array([[i, i + 1, i + 9, i + 8] for i in range(56) if i % 8 != 7])
        self.d = np.zeros((64, 24, 3))
        self.d[27, :, 2] = np.arange(1, 25) * 0.01
        self.lock = np.arange(64) == 27

    def test_invalid_indices_and_morphs(self):
        for q, d in [
            (self.q + 1, self.d),
            (self.q, self.d[:-1]),
            (self.q, self.d * np.nan),
        ]:
            with self.assertRaises(ValueError):
                reduce_faces(None, self.v, q, d, self.v, self.lock, 50)

    def test_seam(self):
        uv = np.zeros((2, 4, 2))
        uv[1] = 1
        out = corner_uv(self.v, self.q[:2], uv, np.array([[0, 1, 9], [1, 2, 10]]))
        np.testing.assert_array_equal(out[0], 0)
        np.testing.assert_array_equal(out[1], 1)

    @unittest.skipUnless(os.getenv("MESHOPT_LIB"), "Optional meshoptimizer v0.25")
    def test_collapse(self):
        ids, tri = reduce_faces(
            os.environ["MESHOPT_LIB"], self.v, self.q, self.d, self.v, self.lock, 50
        )
        self.assertLess(len(tri), 98)
        self.assertIn(27, ids[tri])
        np.testing.assert_array_equal(self.d[ids].max(0), self.d.max(0))
