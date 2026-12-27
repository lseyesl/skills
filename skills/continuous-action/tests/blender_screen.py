"""A prop and a landmark, no armature, no FK, two screen axes."""
import bpy
from pathlib import Path
import json
import runpy
import sys
import tempfile

script = Path(__file__).resolve().parents[1]/"scripts/fit_performance.py"
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_end = 6
scene.render.resolution_x = scene.render.resolution_y = 400
scene.render.resolution_percentage = 50
bpy.ops.object.camera_add(location=(0,0,5))
scene.camera = bpy.context.object
scene.camera.data.type = "ORTHO"
scene.camera.data.ortho_scale = 4
for name,y in (("Box",-1),("Kite",0)):
    bpy.ops.mesh.primitive_cube_add(size=.4,location=(0,y,0))
    bpy.context.object.name = name
kite = bpy.context.object
kite.keyframe_insert("location", frame=1)
kite.location.y = 1
kite.keyframe_insert("location", frame=6)
scene.frame_set(3)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    bpy.ops.wm.save_as_mainfile(filepath=str(root/"input.blend"))
    plan = dict(subject="Kite",reference="Box",frames=[1,6],gap_px=20,span_px=30)
    for axis, expected in (("y","PASS"),("x","REVISE")):
        recipe = root/"plan.json"
        report = root/(axis+".json")
        recipe.write_text(json.dumps(dict(plan,axis=axis)))
        sys.argv = ["blender","--",str(recipe),str(report)]
        try:
            runpy.run_path(str(script),run_name="__main__")
        except ValueError:
            assert expected=="REVISE"
        result=json.loads(report.read_text())
        assert result["status"] == expected and len(result["samples"]) == 6
        assert result["calibration"] is None and scene.frame_current == 3
        if axis=="y":
            assert abs(result["span_px"]-50)<.001
            assert abs(result["min_gap_px"]-30)<.001
    sys.argv[-1] = str(root/"new.json")
    sys.argv += ["--fit",str(root/"forbidden.blend")]
    try:
        runpy.run_path(str(script),run_name="__main__")
    except SystemExit as exc:
        assert exc.code
    assert not (root/"forbidden.blend").exists()
print("SCREEN_ONLY_OK")
