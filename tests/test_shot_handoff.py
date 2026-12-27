"""Shot identity, negative cases and stage order, no Blender required."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/film-directing/scripts"))
import shot_handoff as gate


class TestHandoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.steps = []
        self.log = dict(shot="shot", frames=[1, 5], wave=True, steps=self.steps)
        for kind in gate.STAGES:
            self.steps.append(
                dict(
                    stage=kind,
                    owner="operator",
                    note="checked",
                    files={"artifact": self.save(kind, {"kind": kind})},
                )
            )
        self.take = self.steps[3]["files"]
        self.take["scene"] = self.save("scene", {"take": 1})
        self.take["fit"] = self.save("fit", dict(wave=[1, 2, 4, 5], armature="Rig", span_px=5, gap_px=2))
        spec = dict(kind="control", mode="lock", armature="Rig", frames=[1, 5], distance_m=0.001, degrees=1)
        self.take["plan"] = self.save(
            "plan", dict(checks=[dict(spec, id=i, bone=i + "Foot") for i in ("Left", "Right")])
        )
        row = dict(
            status="PASS",
            measures=[dict(frame=i, failed=False, distance_m=0, degrees=0) for i in range(2, 6)],
        )
        self.tech = dict(
            scene_sha256=self.take["scene"]["sha256"],
            plan_sha256=self.take["plan"]["sha256"],
            status="PASS",
            checks={"Left": row, "Right": row},
        )
        self.take["report"] = self.save("report", self.tech)
        self.cam = dict(
            scene_sha256=self.take["scene"]["sha256"],
            plan_sha256=self.take["fit"]["sha256"],
            status="PASS",
            samples=[dict(frame=i, palm_x=i * 5, gap_px=4, clipped=False) for i in range(2, 5)],
        )
        self.take["camera"] = self.save("camera", self.cam)
        self.review = self.steps[-1]["files"]
        self.review["video"] = self.save("video", {"clip": 1})
        self.visual = dict(
            status="PASS",
            normal_speed=True,
            shot="shot",
            frames=[1, 5],
            scene_sha256=self.take["scene"]["sha256"],
            video_sha256=self.review["video"]["sha256"],
        )
        for k in ("timing", "silhouette", "contact", "expression", "follow"):
            self.visual[k] = dict(frame=3, observation="readable")
        self.review["artifact"] = self.save("review", self.visual)

    def save(self, key, data):
        path = self.root / key
        path.write_text(json.dumps(data))
        return dict(path=key, sha256=gate.sha(path))

    def reject(self):
        with self.assertRaises(ValueError):
            gate.validate(self.root, self.log)

    def test_sequence(self):
        self.assertTrue(gate.validate(self.root, self.log))
        self.steps.pop()
        self.assertFalse(gate.validate(self.root, self.log))
        self.steps.pop(1)
        self.reject()

    def test_stale_scene(self):
        self.take["scene"] = self.save("scene", {"take": 2})
        self.reject()

    def test_missing_frame(self):
        self.tech["checks"]["Left"]["measures"].pop()
        self.take["report"] = self.save("report", self.tech)
        self.reject()

    def test_bad_lock_despite_pass(self):
        self.tech["checks"]["Right"]["measures"][0]["distance_m"] = 0.05
        self.take["report"] = self.save("report", self.tech)
        self.reject()

    def test_occlusion(self):
        self.cam["samples"][0]["gap_px"] = -1
        self.take["camera"] = self.save("camera", self.cam)
        self.reject()

    def test_screen_does_not_require_stance(self):
        self.log.update(wave=False, screen=True)
        plan = json.loads((self.root/"plan").read_text())
        for spec in plan["checks"]:
            spec["mode"] = "step"
        self.take["plan"] = self.save("plan", plan)
        self.tech["plan_sha256"] = self.take["plan"]["sha256"]
        self.take["report"] = self.save("report", self.tech)
        self.take["fit"] = self.save("fit", dict(frames=[2,4],axis="y",span_px=5,gap_px=2))
        self.cam["plan_sha256"] = self.take["fit"]["sha256"]
        for sample in self.cam["samples"]:
            sample["center_px"] = sample.pop("palm_x")
        self.take["camera"] = self.save("camera", self.cam)
        self.assertTrue(gate.validate(self.root,self.log))
        del self.take["camera"]
        self.reject()

    def test_wave_still_requires_both_feet(self):
        plan = json.loads((self.root/"plan").read_text())
        plan["checks"][0]["mode"]="step"
        self.take["plan"] = self.save("plan", plan)
        self.tech["plan_sha256"] = self.take["plan"]["sha256"]
        self.take["report"] = self.save("report",self.tech)
        self.reject()

    def test_visual_pending(self):
        self.visual["normal_speed"] = False
        self.review["artifact"] = self.save("review", self.visual)
        self.reject()


if __name__ == "__main__":
    unittest.main()
