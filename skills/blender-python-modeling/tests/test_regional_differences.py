"""Regressions for local defects missed by a sparse contour or a global score."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_regional_differences import compare, run


class RegionalDifferencesTests(unittest.TestCase):
    def test_detects_bulge_between_unchanged_probes(self):
        reference = np.zeros((240, 240), dtype=bool)
        reference[16:224, 20:180] = True
        model = reference.copy()
        model[103:115, 180:193] = True
        probes = np.arange(20, 220, 20)
        np.testing.assert_array_equal(reference[probes], model[probes])
        result, _ = compare(reference, model, 2, 12)
        self.assertGreater(result["iou"], 0.99)
        self.assertEqual(result["status"], "difference_detected")
        self.assertEqual(result["findings"], [{
            "kind": "model_only", "bbox_xywh": [182, 103, 11, 12],
            "area_px": 132, "max_distance_px": 13.0,
        }])

    def test_detects_internal_eyelid_with_identical_outer_shape(self):
        reference = np.zeros((80, 120), dtype=bool)
        reference[36, 30:80] = True
        model = reference.copy()
        model[36, 47:63] = False
        model[41, 47:63] = True
        result, _ = compare(reference, model, 1, 8)
        self.assertEqual({finding["kind"] for finding in result["findings"]},
                         {"reference_only", "model_only"})

    def test_small_edge_noise_is_tolerated_and_absence_is_flagged(self):
        reference = np.zeros((60, 60), dtype=bool)
        reference[15:40, 8:24] = True
        model = np.roll(reference, 1, axis=1)
        model[53, 53] = True
        result, _ = compare(reference, model, 1, 4)
        self.assertEqual(result["findings"], [])
        missing, _ = compare(reference, np.zeros_like(model), 1, 9999)
        self.assertTrue(missing["candidate_feature_missing"])
        self.assertEqual(missing["findings"][0]["area_px"], 400)

    def test_empty_reference_is_inconclusive(self):
        blank = np.zeros((30, 30), np.uint8)
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            cv2.imwrite(str(base / "empty.png"), blank)
            config = base / "config.json"
            config.write_text(json.dumps({"schema_version": 1, "checks": [{
                "part": "hair", "view": "side", "feature": "strand",
                "reference_mask": "empty.png", "model_mask": "empty.png",
                "tolerance_px": 1, "min_cluster_area_px": 5,
            }]}), encoding="utf-8")
            output = base / "report"
            self.assertEqual(run(config, output), 2)
            report = json.loads((output / "regional-differences.json").read_text())
            self.assertEqual(report["checks"][0]["status"], "not_evaluable")


    def test_whole_image_view_flags_lateral_shape_without_a_feature_list(self):
        reference = np.zeros((70, 80, 4), np.uint8)
        reference[6:65, 12:60] = [148, 131, 128, 255]
        candidate = reference.copy()
        candidate[46:55, 60:73] = [148, 131, 128, 255]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            cv2.imwrite(str(base / "ref.png"), reference)
            cv2.imwrite(str(base / "model.png"), candidate)
            config = base / "input.json"
            config.write_text(json.dumps({"schema_version": 1, "required_views": ["side", "back"],
                "views": [{"view": "side", "reference_image": "ref.png", "model_image": "model.png",
                           "tolerance_px": 2, "min_cluster_area_px": 20}],
            }), encoding="utf-8")
            output = base / "report"
            self.assertEqual(run(config, output), 2)
            report = json.loads((output / "regional-differences.json").read_text())
            self.assertEqual(report["coverage"]["missing_views"], ["back"])
            check = report["checks"][0]
            self.assertEqual(check["part"], "whole_view")
            self.assertEqual(check["reference_mask"]["source"], "alpha")
            self.assertEqual(check["findings"][0]["bbox_xywh"], [62,46,11,9])


    def test_plain_background_guess_preserves_light_parts_and_reports_uncertainty(self):
        reference = np.full((64, 64, 3), (217, 226, 234), np.uint8)
        reference[8:55, 16:44] = [70, 70, 74]
        reference[41:50, 44:54] = [193, 209, 224]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            cv2.imwrite(str(base / "ref.png"), reference)
            cv2.imwrite(str(base / "model.png"), reference)
            config = base / "input.json"
            config.write_text(json.dumps({"schema_version": 1, "views": [{
                "view": "front", "reference_image": "ref.png", "model_image": "model.png",
                "tolerance_px": 1, "min_cluster_area_px": 10,
            }]}), encoding="utf-8")
            output = base / "report"
            self.assertEqual(run(config, output), 2)
            report = json.loads((output / "regional-differences.json").read_text())["checks"][0]
            self.assertTrue(report["reference_mask"]["needs_mask_review"])
            overlay = cv2.imread(str(output / "01-overlay.png"))
            self.assertEqual(overlay[45,50].tolist(), [91,91,91])


if __name__ == "__main__":
    unittest.main()
