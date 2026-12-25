from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from gnm_batch import blend


class BatchTests(unittest.TestCase):
    def test_sparse_mix(self):
        basis = np.eye(3, dtype='f')[:, None, :]
        result = blend('abc', basis, {'Blink': {'a': 1}, 'Both': {'b': .5, 'c': .25}})
        np.testing.assert_array_equal(result[:, 0], [[1, 0, 0], [0, .5, .25]])

    def test_invalid(self):
        for key, recipe in [('Basis', {'a': 1}), ('X', {'missing': 1}),
                            ('X', {'a': np.nan}), ('X', {}), ('X', {'a': 2})]:
            with self.assertRaises(ValueError):
                blend(['a'], np.ones((1, 3, 3)), {key: recipe})


if __name__ == '__main__':
    unittest.main()
