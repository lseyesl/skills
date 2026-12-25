"""blender -b --factory-startup --python-exit-code 1 -P tests/blender_gnm_wardrobe.py"""
from pathlib import Path
import sys
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from gnm_npc import Identity
from gnm_wardrobe import fit_outfit, fit_panel, merge_copy, split_parts

bpy.ops.object.armature_add()
rig = bpy.context.object
bpy.ops.mesh.primitive_cube_add(size=.25)
body = bpy.context.object
body.parent = rig
body.modifiers.new("Skin", "ARMATURE").object = rig
body.vertex_groups.new(name="Bone").add(list(range(8)), 1., "REPLACE")
basis = body.shape_key_add(name="Basis")
for i in range(24):
    key = body.shape_key_add(name="Expression%d" % i)
    key.data[0].co.x += .001 * (i+1)
faces = [p.index for p in body.data.polygons if 0 not in p.vertices]
try:
    fit_panel(body, range(6), "invalid")
except ValueError:
    pass
else:
    raise AssertionError("Accepted an animated cut")
panel = fit_panel(body, faces, "coat", ease=.002)
parts = split_parts(panel, lambda p: str(p.index))
visible = fit_outfit(body, Identity(height=1.1, waist=1.15), faces,
                     floor=-.5, stature=1., eye=.4)
assert body.hide_render and len(body.data.polygons)==6
assert len(visible.data.polygons)==3 and len(visible.data.shape_keys.key_blocks)==25
assert all((k.data[0].co-visible.data.vertices[0].co).length>1e-5
           for k in list(visible.data.shape_keys.key_blocks)[1:])
assert visible.data.vertices[0].co.z != -.125
merged = merge_copy(parts.values(), "outfit")
assert len(merged.data.polygons)==3 and merged.find_armature()==rig
assert all(p.name in bpy.data.objects for p in parts.values())
assert all(v.groups[0].weight==1. for v in merged.data.vertices)
print("PASS retopologized clothing, full backup, keys, shared rig and merge")
