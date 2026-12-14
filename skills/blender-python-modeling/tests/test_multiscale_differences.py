"""Scale contract plus real registered comparisons with the skill's OpenCV environment."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_multiscale_differences import run, validate_scales


class ScaleTests(unittest.TestCase):
    def test_review_requires_native_and_enlargement_before_output(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root) / "results"
            for scales in ([.1, .2], [1, .5], [2, 3], [1, 1], [1, float("inf")]):
                with self.subTest(scales=scales), self.assertRaises(ValueError):
                    run(Path(root) / "unused", out, "regional", scales)
                self.assertFalse(out.exists())
        validate_scales([.5, 2, 1])

    def test_diagnostic_still_requires_distinct_positive_scales(self):
        validate_scales([.1, .2], True)
        for scales in ([1], [1, 1], [1, 0], [1, -1], [1, float("nan")]):
            with self.assertRaises(ValueError):
                validate_scales(scales, True)

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "Run in the skill uv project for OpenCV")
    def test_registered_comparisons(self):
        import cv2
        import numpy as np

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pixels = np.zeros((100, 100), np.uint8)
            pixels[20:80, 20:80] = 255
            self.assertTrue(cv2.imwrite(str(root / "model.png"), pixels))
            pixels[90:92, 90:92] = 255
            self.assertTrue(cv2.imwrite(str(root / "ref.png"), pixels))
            config = root / "config.json"
            view = dict(view="front", reference_mask="ref.png", model_mask="model.png",
                        tolerance_px=0, min_cluster_area_px=1)
            config.write_text(json.dumps(dict(schema_version=1, views=[view])))
            self.assertEqual(run(config, root / "normal", "regional", [1, 2]), 2)
            out = root / "small"
            self.assertEqual(run(config, out, "regional", [.1, .2], diagnostic_only=True), 2)
            report = json.loads((out / "multiscale-differences.json").read_text())
            self.assertTrue(report["diagnostic_only"] and report["requires_review"])
            self.assertFalse(any(row["requires_review"] for row in report["runs"]))
            view["model_mask"] = "ref.png"
            config.write_text(json.dumps(dict(schema_version=1, views=[view])))
            self.assertEqual(run(config, root / "same", "regional", [1, 2]), 0)
            pixels[90:92, 90:92] = 0
            pixels[pixels > 0] = 1
            self.assertTrue(cv2.imwrite(str(root / "labels.png"), pixels))
            labels = dict(view="front", reference_labels="labels.png", model_labels="labels.png")
            config.write_text(json.dumps(dict(schema_version=1, views=[labels])))
            self.assertEqual(run(config, root / "inside", "interior", [1, 2]), 0)


if __name__ == "__main__":
    unittest.main()
