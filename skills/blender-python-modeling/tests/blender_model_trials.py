"""Host-side integration test. Arguments: Blender executable, new run directory."""
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from model_trials import run, file_input

blender, directory = sys.argv[1:]
root = Path(directory).resolve()
root.mkdir(parents=True)
source = root / "source.blend"
subprocess.run([blender, "--background", "--factory-startup", "--python-exit-code", "1",
                "--python-expr", f"import bpy; bpy.ops.mesh.primitive_cube_add(size=0.4, location=(-1.5,0,0)); bpy.context.object.name='Body'; bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})"],
               check=True)
before = file_input(source)
cases = {
    "crash": "obj.location.x = 3; raise RuntimeError('forced failure')",
    "moved": "scene.objects['Body'].location.z += 1",
    "damage": "obj.data.clear_geometry()",
    "good": "assert obj.location.x == 0; obj.data.vertices[0].co.z -= 0.75",
}
for key, code in cases.items():
    (root / f"{key}.py").write_text(f'def edit(scene):\n    obj = scene.objects["Cube"]\n    {code}\n')
plan = root / "input.json"
plan.write_text(json.dumps({
    "source": source.name, "protect": {"Cube": "topology", "Body": "mesh"},
    "edits": {key: key + ".py" for key in cases},
    "views": [{"target": [0, 0, 0], "direction": [1, -2, 1], "span": 4},
              {"target": [0, 0, 0], "direction": [0, -1, 0], "span": 4}],
    "studio": {"center": [0, 0, 0], "scale": 2}, "resolution": 128, "samples": 2
}))
out = root / "trials"
success = run(blender, plan, out)
results = json.loads((out / "results.json").read_text())
assert not success and results["good"] == "needs_visual_review", results
assert all(results[key].startswith("rejected") for key in ("crash", "damage", "moved"))
assert "forced failure" in (out / "crash/edit.log").read_text()
assert "Protected mesh" in (out / "damage/review.log").read_text()
assert "Protected mesh" in (out / "moved/review.log").read_text()
assert before == file_input(source)
assert (out / "good/view0-clay.png").read_bytes() != (out / "base/view0-clay.png").read_bytes()
print("PASS", results)
