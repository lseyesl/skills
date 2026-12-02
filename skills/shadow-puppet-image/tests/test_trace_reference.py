import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from review_vector import inspect_drawing
from trace_reference import main, trace


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "reference.png"
        img = Image.new("RGB", (16, 12), "#eac78a")
        img.paste("#99452f", (3, 2, 12, 10))
        img.paste("black", (7, 4, 10, 5))
        img.save(self.source)

    def test_opaque_crop_shapes_and_editable_ids(self):
        drawing, report = trace(self.source, (2, 1, 12, 10), None, None, 4)
        self.assertEqual(report["crop_xywh"], [2, 1, 12, 10])
        self.assertEqual(report["groups"][0]["visible_pixels"], 120)
        self.assertEqual(report["background"], "opaque_visible_crop_includes_background")
        self.assertEqual(report["hidden_geometry"], "unknown")
        path = self.root / "draft.svg"
        drawing.write(path)
        result = inspect_drawing(path, ["region-visible-crop"])
        self.assertEqual(result["viewBox"], [0, 0, 12, 10])
        self.assertEqual(result["path_count"], 3)

    def test_ownership_transparency_and_masks_on_exportable_groups(self):
        mask = Image.new("L", (16, 12))
        mask.paste(128, (3, 2, 12, 10))
        mask.putpixel((5, 5), 0)
        mask_path = self.root / "mask.png"
        mask.save(mask_path)
        spec = self.root / "regions.json"
        spec.write_text(json.dumps({"size": [12, 10], "regions": [
            {"id":"face", "polygon":[[0,0],[12,0],[12,10],[0,10]]},
            {"id":"eye", "polygon":[[5,3],[8,3],[8,4],[5,4]]}]}))
        drawing, report = trace(self.source, (2,1,12,10), mask_path, spec, 4)
        visible = {g["name"]: g["visible_pixels"] for g in report["groups"]}
        self.assertEqual(visible, {"unassigned": 0, "face": 63, "eye": 8})
        self.assertEqual(report["background"], "user_mask")
        groups = {n.get("id"):n for n in drawing.getroot().iter()}
        self.assertEqual(groups["region-eye"].get("mask"), "url(#trace-opacity)")
        self.assertEqual(groups["region-face"].get("mask"), "url(#trace-opacity)")
        self.assertIsNone(groups["artwork"].get("mask"))
        paths = list(groups["trace-opacity"])
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0].get("d").count("M"), 2)
        self.assertAlmostEqual(float(paths[0].get("opacity")), 8/15, places=3)

    def test_cli_error_leaves_no_partial_output_or_overwrite(self):
        out = self.root / "out"
        with patch.object(sys, "argv", ["trace",str(self.source),str(out),"--crop","15","0","2","1"]), \
             contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main()
        self.assertFalse(out.exists())
        with patch.object(sys, "argv", ["trace",str(self.source),str(out)]):
            main()
        before = (out/"draft.svg").read_bytes()
        with patch.object(sys, "argv", ["trace",str(self.source),str(out)]), \
             contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main()
        self.assertEqual((out/"draft.svg").read_bytes(),before)

    def test_bad_guide_or_empty_input(self):
        spec = self.root / "regions.json"
        spec.write_text('{"size":[20,20],"regions":[]}')
        with self.assertRaisesRegex(ValueError, "size"):
            trace(self.source, None, None, spec, 3)
        invisible = self.root / "empty.png"
        Image.fromarray(np.zeros((2,2,4), dtype="uint8")).save(invisible)
        with self.assertRaisesRegex(ValueError, "no visible"):
            trace(invisible, None, None, None, 2)

    def test_embedded_images_and_missing_groups_fail_structure_audit(self):
        drawing = self.root / "fake.svg"
        drawing.write_text('<svg viewBox="0 0 10 10"><g id="face"><image href="face.jpg"/></g></svg>')
        with self.assertRaisesRegex(ValueError, "image"):
            inspect_drawing(drawing, ["face"])
        drawing.write_text('<svg viewBox="0 0 10 10"><g id="face"><path d="M0 0H3V4Z"/></g></svg>')
        with self.assertRaisesRegex(ValueError, "eye"):
            inspect_drawing(drawing, ["eye"])


if __name__ == "__main__":
    unittest.main()
