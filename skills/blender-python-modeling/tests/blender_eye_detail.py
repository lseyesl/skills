"""Run with factory startup, using a synthetic mesh and a pair of globes."""
import json
from math import pi
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets/addons"))
import artisan_face_studio_addon as addon

addon.register()
context = bpy.context
bpy.ops.object.armature_add()
rig = context.object
rig[addon.LAYOUT] = json.dumps({"id": "test", "sliders": [
    ["brow", "eyes", "brow", ""], ["nose", "nose", "nose", ""],
]})
rig["face_brow"] = 0.45
rig["face_nose"] = 0.25
bpy.ops.mesh.primitive_grid_add(x_subdivisions=40, y_subdivisions=40, size=6,
                               rotation=(pi / 2, 0, 0), location=(0, -0.4, 0))
body = context.object
body.modifiers.new("rig", "ARMATURE").object = rig
for x, side in [(1.3, "L"), (-1.3, "R")]:
    bpy.ops.mesh.primitive_uv_sphere_add(location=(x, 0, 0))
    eye = context.object
    eye.name = "Eye." + side
    eye.parent = body
    eye.matrix_parent_inverse = body.matrix_world.inverted()
context.view_layer.objects.active = rig
context.view_layer.update()

body.shape_key_add(name="Basis")
body.shape_key_add(name="Existing")
keys = body.data.shape_keys
keys.use_relative = False
keys.eval_time = 5
original = rig[addon.LAYOUT], set(rig.keys()), addon.current_values(rig)
try:
    addon.add_eye_detail(context, rig)
except ValueError as error:
    assert "绝对形态键" in str(error)
else:
    raise AssertionError("Accepted absolute keys")
assert not keys.use_relative and keys.eval_time == 5 and len(keys.key_blocks) == 2
assert original == (rig[addon.LAYOUT], set(rig.keys()), addon.current_values(rig))

# Only the synthetic fixture changes mode here. The operator must never convert it.
keys.use_relative = True
assert addon.add_eye_detail(context, rig)
assert not addon.add_eye_detail(context, rig)
assert len(keys.key_blocks) == 38
assert len(keys.animation_data.drivers) == 36


def vertices():
    evaluated = body.evaluated_get(context.evaluated_depsgraph_get())
    return [v.co.copy() for v in evaluated.data.vertices]


before = vertices()
addon.set_values(rig, {"lid_both_upper_arc": .3, "lid_l_upper_arc": .6,
                       "lid_r_upper_arc": -.7}, context)
assert max((a-b).length for a, b in zip(before, vertices())) > .001
assert all(driver.is_valid for driver in keys.animation_data.drivers)
assert abs(keys.key_blocks["LidDetail.l.upper_arc.+1"].value - .9) < 1e-5
assert abs(keys.key_blocks["LidDetail.r.upper_arc.-1"].value - .4) < 1e-5
for bank in ("l", "both", "r"):
    context.scene.face_studio_lid_bank = bank
    expected = addon.current_values(rig)
    expected["lid_" + bank + "_upper_arc"] = 0.
    assert bpy.ops.face_studio.reset(lid_scope="bank") == {"FINISHED"}
    assert addon.current_values(rig) == expected
addon.set_values(rig, {"lid_r_tilt": .2, "lid_both_tilt": .1}, context)
bpy.ops.face_studio.reset(lid_scope="all")
assert not any(v for k, v in addon.current_values(rig).items() if k.startswith("lid_"))
assert rig["face_brow"] == .45 and rig["face_nose"] == .25
addon.set_values(rig, {"lid_l_tilt": .8}, context)
bpy.ops.face_studio.reset(section="eyes", stage="detail")
assert not rig["face_brow"] and not rig["face_lid_l_tilt"] and rig["face_nose"] == .25
addon.unregister()
print("EYE_DETAIL_OK")
