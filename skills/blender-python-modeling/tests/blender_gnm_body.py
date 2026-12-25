"""Opt-in V4 regression. Run in the host Python with local weights, never download."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
from blockout_gate import load_plan


def run(blender, weights, root):
    root.mkdir(parents=True, exist_ok=False)
    plan = root / "plan.json"
    shutil.copyfile(SKILL / "assets/modeling-plan-template.json", plan)
    dest = root / json.loads(plan.read_text())["modules"][0]["source_snapshot"]
    dest.parent.mkdir()
    config = {
        "identity": {"skel_left_knee": .06, "skel_right_knee": .06, "hand_000": .5,
                     "body_000": .4, "face_000": 1.2},
        "frames": [
            {}, {"rotations": {"left_hand_index_3": [.9, 0, 0]}},
            {"rotations": {"left_elbow": [-.8, 0, 0], "left_hand": [.6, .1, .3]},
             "translation": [.03, 0, 0]},
            {"rotations": {"hips": [0, 3.13, 0]}},
            {"rotations": {"hips": [0, -3.13, 0]}},
        ],
    }
    (root / "config.json").write_text(json.dumps(config, indent=2))
    files = [weights, Path(__file__), SKILL / "tests/blender_wardrobe.py",
             *sorted((SKILL / "scripts").glob("wardrobe*.py")), SKILL / "scripts/garment_fit.py", SKILL / "scripts/gnm_body.py",
             SKILL / "scripts/gnm_body_rig.py", root / "config.json"]
    (root / "inputs.json").write_text(json.dumps({
        "checks": "cold start, <0.01 mm, finger response >1 mm, no half-frame flip, reject twist wrap",
        "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    }, indent=2))
    env = os.environ.copy()
    with (root / "generate.log").open("w") as log:
        subprocess.run([sys.executable, str(SKILL / "scripts/gnm_body.py"), str(weights),
                        str(root / "body.npz"), "--config", str(root / "config.json")],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    with np.load(root / "body.npz") as data:
        delta = np.linalg.norm(data["expected"][1] - data["bind"], axis=1)
        assert delta.max() > .001
    env.pop("PYTHONPATH", None)
    with (root / "blender.log").open("w") as log:
        subprocess.run([blender, "--background", "--factory-startup", "--disable-autoexec",
                        "--python-exit-code", "1", "--python", str(Path(__file__).resolve()),
                        "--", str(root / "body.npz"), str(dest)], check=True, env=env,
                       stdout=log, stderr=subprocess.STDOUT)
    report = json.loads(dest.with_suffix(".check.json").read_text())
    assert report["passed"] and report["midpoints"] == 4 and report["weight_error"] < 1e-6
    assert report["vertices_over_four"] == 544 and report["max_influences"] == 6
    assert Path(load_plan(plan)["modules"][0]["source_snapshot"]) == dest
    print("GNM_BODY_OK", root, report)


def blender_check(source, dest):
    import bpy
    from mathutils import Matrix, Vector
    from gnm_body_rig import main, track

    main(source, dest)
    sys.path.insert(0, str(SKILL / "tests"))
    from blender_wardrobe import regression
    scene = bpy.context.scene
    rig = bpy.data.objects["GNM Rig"]
    scene.frame_set(4, subframe=.5)
    q = rig.pose.bones["hips"].matrix_basis.to_quaternion()
    assert abs(q.w) < .01, "Unexpected half-turn through the forward pose"
    try:
        list(track([(0, 3.13, 0), (0, -3.13, 0)], Matrix.Identity(3),
                   "left_hand", Vector((0, 1, 0))))
    except ValueError as error:
        assert "Ambiguous twist" in str(error)
    else:
        raise AssertionError("Unsafe fractional twist accepted")
    regression()


if __name__ == "__main__":
    if "--" in sys.argv:
        blender_check(*map(Path, sys.argv[sys.argv.index("--") + 1:]))
    else:
        run(sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
