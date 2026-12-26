"""Verify blink reopening, delayed response, angular cap and overwrite refusal."""

import bpy
import importlib.util
import math
from pathlib import Path
import tempfile

script = Path(__file__).resolve().parents[1] / "scripts/performance_layers.py"
spec = importlib.util.spec_from_file_location("layers", script)
layers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(layers)
scene = bpy.context.scene
scene.frame_end = 12
mesh = scene.objects["Cube"]
mesh.shape_key_add(name="Basis")
mesh.shape_key_add(name="Blink")
bpy.ops.object.armature_add()
rig = bpy.context.object
bone = rig.pose.bones[0]
for f, a in [(1, 0), (4, 1), (12, 1)]:
    bone.rotation_quaternion = (math.cos(a / 2), math.sin(a / 2), 0, 0)
    bone.keyframe_insert("rotation_quaternion", frame=f)
bpy.ops.object.empty_add()
pivot = bpy.context.object
pivot.name = "Ribbon"
plan = dict(
    faces=[dict(object="Cube", keys=dict(Blink=[[1, 0], [4, 1], [7, 0]]))],
    follow=[
        dict(
            object=pivot.name,
            armature=rig.name,
            bone=bone.name,
            axis=[1, 0, 0],
            gain=0.8,
            delay=3,
            limit_deg=12,
        )
    ],
)
layers.apply(scene, plan)
with tempfile.TemporaryDirectory() as tmp:
    path = str(Path(tmp) / "layers.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path, use_scripts=False)
    scene = bpy.context.scene
    for frame, value, angle in [(1, 0, 0), (4, 1, 12), (12, 0, 0)]:
        scene.frame_set(frame)
        assert abs(scene.objects["Cube"].data.shape_keys.key_blocks["Blink"].value - value) < 0.001
        assert abs(math.degrees(scene.objects["Ribbon"].rotation_quaternion.angle) - angle) < 0.01
    try:
        layers.apply(scene, plan)
    except ValueError:
        pass
    else:
        raise AssertionError("Replaced existing animation")
print("LAYERS_OK")
