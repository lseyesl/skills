"""Run in the NumPy host environment. No model download required."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from gnm_body import body_backend, generate, inputs
from types import SimpleNamespace
from unittest.mock import patch


class BodyTests(unittest.TestCase):
    def parse(self, config):
        return inputs(config, ["face_000", "skel_left_knee"], ["hips", "left_elbow"])

    def test_default(self):
        identity, rotations, offsets, fps = self.parse({})
        self.assertEqual(fps, 24)
        self.assertEqual(rotations.shape, (1, 2, 3))
        self.assertFalse(identity.any() or rotations.any() or offsets.any())

    def test_sparse_named_frames(self):
        config = {"identity": {"skel_left_knee": .08}, "frames": [
            {"rotations": {"left_elbow": [-1, 0, 0]}, "translation": [0, 1, 0]}, {}
        ]}
        identity, rot, offset, _ = self.parse(config)
        np.testing.assert_allclose(identity, [0, .08])
        np.testing.assert_array_equal(rot[0, 1], [-1, 0, 0])
        np.testing.assert_array_equal(offset[0], [0, 1, 0])
        self.assertFalse(rot[1].any() or offset[1].any())

    def test_invalid_inputs(self):
        for bad in [{"frames": []}, {"fps": 0}, {"identity": {"skel_left_knee": -1}},
                    {"identity": {"face_000": float("nan")}}, {"identity": {"head_001": 1}},
                    {"frames": [{"translation": [0]}]}, {"frames": [{"rotations": {"bad": []}}]},
                    {"frame": {}}, {"frames": [{"translation": [0, 0, float("inf")]}]}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.parse(bad)

    def test_fingertip_is_a_marker(self):
        joints = ["left_hand_index_3", "left_hand_index_4"]
        with self.assertRaisesRegex(ValueError, "fingertip marker"):
            inputs({"frames": [{"rotations": {joints[1]: [0, .9, 0]}}]}, [], joints)
        _, rot, _, _ = inputs({"frames": [{"rotations": {
            joints[0]: [.5, 0, 0], joints[1]: [0, 0, 0]}}]}, [], joints)
        self.assertEqual(rot[0, 0, 0], .5)

    def test_head_only_backend(self):
        old = SimpleNamespace(__file__="head-only", GNMVariant=SimpleNamespace(HEAD="head"))
        with patch.dict(sys.modules, {"gnm.shape": SimpleNamespace(gnm_numpy=old)}):
            with self.assertRaisesRegex(RuntimeError, "head-only.*PYTHONPATH"):
                body_backend()

    def test_wrong_model_and_existing_output(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "source"
            path.write_bytes(b"marker")
            output = Path(root) / "body.npz"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                generate(path, {}, output)
            self.assertFalse(output.exists())
            with self.assertRaises(FileExistsError):
                generate(path, {}, path)
            self.assertEqual(path.read_bytes(), b"marker")


if __name__ == "__main__":
    unittest.main()
