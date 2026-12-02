"""Run a tiny nonzero-start clip through the same entry point as the examples."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/rehearse_shot.py"
SPLITTER = SCRIPT.parents[2] / "shadow-puppet-part-splitter/scripts"
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(0, str(SPLITTER))
from puppet_core import normalize
from rehearse_shot import shot_density
from toolbox import evaluated_poses, motion_clips


class ShotDensity(unittest.TestCase):
    def test_rotated_offscreen_cel_does_not_set_export_density(self):
        rig = normalize(dict(schema_version="1.0", coordinate_system="image-pixels-y-down",
                             source_size=[24, 24], nodes=[dict(id="pole", pivot_global=[0, 0])],
                             parts=[dict(id="strip", node="pole", pixel_size=[1, 8])]))
        pose = dict(frame=1, angles={"pole": 45}, scales={"pole": [8, 8]}, translations={"pole": [4, -20]})
        self.assertEqual(shot_density(rig, [pose]), dict(peak_scale=0, export_scale=1, parts={}))

    def test_scaled_parent_and_rotating_child_peak_between_keys(self):
        nodes = [dict(id="root", pivot_global=[12, 12]),
                 dict(id="face", parent="root", pivot_global=[12, 12]),
                 dict(id="away", pivot_global=[0, 0])]
        parts = [dict(id=node, node=node, crop_origin=[10, 10], pixel_size=[4, 4])
                 for node in ("face", "root", "away")]
        rig = normalize(dict(schema_version="1.0", coordinate_system="image-pixels-y-down",
                             source_size=[24, 24], nodes=nodes, parts=parts))
        keys = [dict(frame=n, angles={"face": angle}, draw_order=["face", "away"],
                     scales={"root": [2, 1], "face": [-3, 1], "away": [20, 20]})
                for n, angle in [(10, -60), (12, 60)]]
        _, clips, _ = motion_clips(rig, {"clips": [dict(id="test", frames=keys)]})
        _, keys, pins = clips[0]
        density = shot_density(rig, evaluated_poses(rig, keys, pins))
        self.assertEqual(density["export_scale"], 6)
        self.assertEqual(density["parts"], {"face": {"peak_scale": 6, "frame": 11}})


@unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
class Rehearsal(unittest.TestCase):
    def test_rehearsal_retains_media_and_audits_rendered_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            Image.new("RGBA", (6, 6), "red").save(root / "part.png")
            manifest = dict(schema_version="1.0", coordinate_system="image-pixels-y-down",
                            source_size=[24, 24], nodes=[dict(id="base", pivot_global=[0, 0])],
                            parts=[dict(id="token", file="part.png", node="base", pixel_size=[6, 6])])
            keys = [dict(frame=10), dict(frame=12, draw_order=[])]
            motion = dict(fps=12, clips=[dict(id="hide", frames=keys)])
            contact = dict(id="held", node="base", point=[0, 0], target=dict(point=[0, 0]),
                           frames=[10, 12], tolerance_px=0, require_drawn=["token"])
            shot = dict(manifest="rig.json", motion="move.json", clip="hide", contacts="contact.json",
                        beats=[dict(frame=10, label="Hold"), dict(frame=12, label="Hide")])
            for name, data in (("rig", manifest), ("move", motion), ("contact", [contact]), ("shot", shot)):
                (root / (name + ".json")).write_text(json.dumps(data))
            out = root / "take"
            proc = subprocess.run([sys.executable, str(SCRIPT), "--shot", str(root / "shot.json"),
                                   "--output", str(out)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1, proc.stderr)
            report = json.loads((out / "review.json").read_text())
            self.assertEqual((report["frames"], report["start_frame"], report["contact_status"]), (3, 10, "fail"))
            contacts = json.loads((out / "contacts.json").read_text())["contacts"][0]
            self.assertEqual(contacts["missing_draw_parts"], [dict(frame=12, parts=["token"])])
            density = json.loads((out / report["density"]).read_text())
            self.assertEqual((density["export_scale"], density["undersampled_parts"]), (1, []))
            preview = json.loads((out / "preview/preview.json").read_text())
            self.assertTrue(all(Path(path).is_file() for path in preview["clips"][0]["media"]))
            self.assertTrue((out / "shot.mp4").stat().st_size)
            with Image.open(out / "beats.jpg") as board:
                board.verify()

    @unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
    def test_closeup_exports_svg_from_the_shot_entrypoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            Image.new("RGBA", (4, 4), "red").save(root / "cel.png")
            (root / "face.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" '
                'width="24" height="24" viewBox="0 0 24 24"><g id="eye">'
                '<rect x="4" y="4" width="4" height="4" fill="blue"/></g></svg>')
            rig = dict(schema_version="1.0", coordinate_system="image-pixels-y-down", source_size=[24, 24],
                       nodes=[dict(id="head", pivot_global=[4, 4])],
                       parts=[dict(id="face", node="head", file="cel.png", crop_origin=[4, 4], pixel_size=[4, 4])])
            sources = dict(schema_version=1, layers=[dict(source="face.svg", groups={"face": "eye"})])
            motion = dict(fps=12, clips=[dict(id="zoom", frames=[dict(frame=2, scales={"head": [2.5, 2.5]})])])
            shot = dict(manifest="rig.json", svg_sources="sources.json", motion="move.json", clip="zoom",
                        beats=[dict(frame=2, label="Closeup")])
            for name, data in (("rig", rig), ("sources", sources), ("move", motion), ("shot", shot)):
                (root / (name + ".json")).write_text(json.dumps(data))
            take = root / "take"
            subprocess.run([sys.executable, str(SCRIPT), "--shot", str(root / "shot.json"),
                            "--output", str(take)], check=True, capture_output=True)
            density = json.loads((take / "density.json").read_text())
            self.assertEqual((density["peak_scale"], density["export_scale"]), (2.5, 3))
            self.assertFalse(density["undersampled_parts"])
            part = json.loads((take / "assets/rig.json").read_text())["parts"][0]
            self.assertEqual((part["pixel_size"], part["crop_origin"]), ([12, 12], [4, 4]))
            with Image.open(take / "preview/clip-000/frames/00000000.png") as image:
                self.assertEqual(image.getpixel((9, 9))[:3], (0, 0, 255))


if __name__ == "__main__":
    unittest.main()
