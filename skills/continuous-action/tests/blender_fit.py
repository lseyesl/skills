"""Small connected FK fixture with a drifting base and independently moving wrist."""

import bpy
import json
from pathlib import Path
import runpy
import sys
import tempfile

script = Path(__file__).resolve().parents[1] / "scripts/fit_performance.py"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.object.armature_add(enter_editmode=True)
rig = bpy.context.object
rig.name = "Host"
bones = rig.data.edit_bones
root = bones[0]
root.name = "Body"
root.head = (0, 0, 0.4)
root.tail = (0, 0, 0.66)


def chain(side, roles, points):
    parent = root
    for role, start, end in zip(roles, points, points[1:]):
        bone = bones.new(side + role)
        bone.head, bone.tail = start, end
        bone.parent = parent
        bone.use_connect = parent != root
        parent = bone


for side, x in [("Right", -0.09), ("Left", 0.09)]:
    chain(
        side, ["UpperLeg", "LowerLeg", "Foot"], [(x, 0, 0.4), (x, -0.05, 0.24), (x, 0, 0.08), (x, -0.1, 0.06)]
    )
chain(
    "Right",
    ["UpperArm", "LowerArm", "Hand"],
    [(-0.16, 0, 0.6), (-0.31, 0, 0.5), (-0.44, 0, 0.42), (-0.5, 0, 0.39)],
)
bpy.ops.object.mode_set(mode="OBJECT")
scene = bpy.context.scene
scene.frame_end = 15
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.render.resolution_percentage = 100
bpy.ops.object.camera_add(location=(0, -4, 0.62), rotation=(1.57079633, 0, 0))
scene.camera = bpy.context.object
scene.camera.data.type = "ORTHO"
scene.camera.data.ortho_scale = 2.5
for name, location, radius, bone in [
    ("Face", (0, 0, 0.89), 0.23, "Body"),
    ("Palm", (-0.47, 0, 0.405), 0.045, "RightHand"),
]:
    bpy.ops.mesh.primitive_cube_add(size=radius * 2, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.vertex_groups.new(name=bone).add(list(range(8)), 1, "REPLACE")
    obj.modifiers.new("Skin", "ARMATURE").object = rig
for f, d in [(1, 0), (4, -0.2), (7, 0.15), (10, -0.2), (12, 0.15), (15, 0)]:
    base = rig.pose.bones["Body"]
    base.location.x = d * 0.045
    base.keyframe_insert("location", frame=f)
    forearm = rig.pose.bones["RightLowerArm"]
    forearm.rotation_quaternion = (1, d, 0, d)
    forearm.keyframe_insert("rotation_quaternion", frame=f)
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    bpy.ops.wm.save_as_mainfile(filepath=str(path / "input.blend"))
    plan = dict(
        armature="Host", side="Right", face="Face", palm="Palm", wave=[1, 4, 12, 15], gap_px=3, span_px=10
    )
    (path / "plan.json").write_text(json.dumps(plan))
    sys.argv = [
        "blender",
        "--",
        str(path / "plan.json"),
        str(path / "report.json"),
        "--fit",
        str(path / "out.blend"),
    ]
    runpy.run_path(str(script), run_name="__main__")
    report = json.loads((path / "report.json").read_text())
    assert report["status"] == "PASS" and len(report["samples"]) == 9
    assert report["scene_sha256"] != report["source_sha256"]
    rig = bpy.data.objects["Host"]
    for frame in range(1, 16):
        bpy.context.scene.frame_set(frame)
        for name in ["LeftFoot", "RightFoot"]:
            foot = rig.pose.bones[name]
            assert (foot.head - foot.bone.head_local).length < 1e-5
print("FIT_REOPEN_OK")
