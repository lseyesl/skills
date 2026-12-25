"""Regressions for semantic changes with fixed silhouettes."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_interior_differences import check_part, interior, run


class InteriorDifferencesTests(unittest.TestCase):
    def setUp(self):
        self.names = {1: "skin", 2: "hair", 3: "beard", 4: "eye"}
        self.reference = np.zeros((70, 80), dtype=np.uint8)
        self.reference[8:62, 8:72] = 1
        self.reference[8:25, 12:60] = 2
        self.reference[45:58, 30:50] = 3
        self.reference[30:34, 45:54] = 4
        self.model = self.reference.copy()

    def check_feature(self, feature_id, margin=3, tolerance=1, minimum=10):
        _, valid = interior(self.reference, self.model, margin)
        return check_part(self.reference, self.model, valid, {"id": feature_id},
                          self.names, tolerance, minimum)[0]

    def test_missing_beard_detected_with_identical_silhouette(self):
        self.model[self.model == 3] = 1
        np.testing.assert_array_equal(self.model != 0, self.reference != 0)
        result = self.check_feature(3)
        self.assertEqual(result["status"], "difference_detected")
        self.assertEqual(result["reference_part_replaced_by"], {"skin": 260})
        self.assertEqual(result["findings"][0]["bbox_xywh"], [30, 45, 20, 13])

    def test_eye_shift_has_two_directions(self):
        self.model[self.model == 4] = 1
        self.model[33:37, 45:54] = 4
        result = self.check_feature(4)
        self.assertEqual({item["kind"] for item in result["findings"]}, {"reference_only","model_only"})
        self.assertEqual(result["model_part_replaces"], {"skin": 18})

    def test_outer_boundary_offsets_are_excluded(self):
        self.model[8:10, 12:60] = 1
        result = self.check_feature(2, tolerance=0)
        self.assertEqual(result["status"], "no_difference_above_threshold")
        self.assertGreater(result["reference_excluded_px"], 0)

    def test_unknown_in_reference_requires_review(self):
        self.reference[self.reference == 4] = 255
        result = self.check_feature(4)
        self.assertEqual(result["status"], "not_evaluable")

    def test_declared_absence_flags_even_a_small_extra(self):
        self.reference[self.reference == 4] = 1
        self.model[self.model == 4] = 1
        self.model[32,50] = 4
        _, valid = interior(self.reference, self.model, 3)
        result, *_ = check_part(self.reference, self.model, valid,
                                {"id": 4, "reference_visibility": "absent"}, self.names, 2, 20)
        self.assertEqual(result["status"], "difference_detected")
        self.assertEqual(result["model_part_replaces"], {"skin": 1})

    def test_cli_report_keeps_view_and_part_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            self.model[self.model == 3] = 1
            cv2.imwrite(str(base / "ref.png"), self.reference)
            cv2.imwrite(str(base / "model.png"), self.model)
            config = base / "input.json"
            config.write_text(json.dumps({"schema_version": 1, "labels": self.names, "views": [{
                "view": "front", "reference_labels": "ref.png", "model_labels": "model.png",
                "boundary_margin_px": 3, "tolerance_px": 1, "min_cluster_area_px": 10,
                "features": [{"id": 3}, {"id": 4}],
            }]}), encoding="utf-8")
            output = base / "out"
            self.assertEqual(run(config, output), 2)
            report = json.loads((output / "interior-differences.json").read_text())
            self.assertTrue(report["requires_review"])
            self.assertTrue((output / "01-part-003.png").is_file())
            self.assertEqual(report["views"][0]["features"][1]["status"], "no_difference_above_threshold")


    def test_omitted_features_check_every_visible_label_including_model_only(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            self.model[18:22,20:25] = 16
            cv2.imwrite(str(base / "ref.png"), self.reference)
            cv2.imwrite(str(base / "model.png"), self.model)
            config = base / "input.json"
            config.write_text(json.dumps({"schema_version": 1, "views": [{
                "view": "front", "reference_labels": "ref.png", "model_labels": "model.png",
            }]}), encoding="utf-8")
            output = base / "report"
            self.assertEqual(run(config, output), 2)
            report = json.loads((output / "interior-differences.json").read_text())["views"][0]
            parts = {part["label_id"]: part for part in report["features"]}
            self.assertEqual(report["unchecked_label_ids"], [])
            self.assertTrue({1,2,3,4,16} <= parts.keys())
            self.assertEqual(parts[16]["reference_visibility"], "absent")
            self.assertEqual(parts[16]["status"], "difference_detected")

    def test_appearance_finds_an_unlabeled_patch_and_tracks_missing_view(self):
        reference = np.zeros((64, 64, 4), np.uint8)
        reference[6:58, 6:58] = [130, 130, 130, 255]
        candidate = reference.copy()
        candidate[31:43, 44:54, :3] = [23, 45, 213]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            cv2.imwrite(str(base / "ref.png"), reference)
            cv2.imwrite(str(base / "model.png"), candidate)
            config = base / "input.json"
            config.write_text(json.dumps({"schema_version": 1, "required_views": ["front", "side"],
                "views": [{"view": "front", "reference_image": "ref.png", "model_image": "model.png"}],
            }), encoding="utf-8")
            output = base / "report"
            self.assertEqual(run(config, output), 2)
            report = json.loads((output / "interior-differences.json").read_text())
            self.assertEqual(report["coverage"]["missing_views"], ["side"])
            view = report["views"][0]
            self.assertEqual(view["features"], [])
            self.assertEqual(view["appearance"]["status"], "difference_detected")
            self.assertTrue((output / "01-appearance.png").is_file())
            kinds = {finding["kind"] for finding in view["appearance"]["findings"]}
            self.assertEqual(kinds, {"color_or_tone", "model_edge_only"})

    def test_interior_does_not_count_patch_outside_common_silhouette(self):
        reference = np.zeros((60, 60, 4), np.uint8)
        reference[8:53, 8:42] = [150, 150, 150, 255]
        candidate = reference.copy()
        candidate[22:32, 42:49] = [150, 150, 150, 255]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            cv2.imwrite(str(base / "ref.png"), reference)
            cv2.imwrite(str(base / "model.png"), candidate)
            config = base / "input.json"
            config.write_text(json.dumps({"schema_version": 1, "views": [{
                "view": "front", "reference_image": "ref.png", "model_image": "model.png",
            }]}), encoding="utf-8")
            self.assertEqual(run(config, base / "report"), 0)


if __name__ == "__main__":
    unittest.main()
