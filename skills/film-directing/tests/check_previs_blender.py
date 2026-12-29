"""Opt-in real Blender regression. Run with Python, Pillow, Blender and FFmpeg."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class PrevisBlenderTest(unittest.TestCase):
    def test_occlusion_leak_crossing(self):
        folder = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"render"
            spec = Path(tmp)/"events.json"
            spec.write_text(json.dumps([dict(id="protect",focus="reveal",start=0,peak=6,end=12,
                target="key",purpose="read",rules=[dict(metric="visible",op="min",value=.05,level="hard")])]))
            subprocess.run([sys.executable, str(folder.parent/"scripts/previs.py"),
                            str(folder/"fixtures/previs-fault.json"), str(out), "--events",str(spec)], check=True)
            audit = json.loads((out/"take01/feedback.json").read_text())
            self.assertEqual(audit["hard_errors"], [["protect","visible"]])
            self.assertEqual(audit["events"][0]["longest_hidden"],4)
            self.assertEqual(audit["events"][0]["cuts"],[8])
            self.assertEqual(audit["events"][0]["rules"][0]["failed"],[4,5,6,7])
            report = json.loads((out/"take01/geometry.json").read_text())
            self.assertEqual(report["axis_changes"], [8])
            self.assertEqual(report["windows"][0]["inspect"], [4,5,6,7])
            self.assertEqual(report["windows"][1]["inspect"], [0,1,2,3])
            self.assertIsNone(report["cuts"][0]["anchor_delta"]["key"])
            self.assertTrue((out/"take01/stage.blend").stat().st_size)
            self.assertTrue((out/"compare.mp4").stat().st_size)


if __name__ == "__main__":
    unittest.main()
