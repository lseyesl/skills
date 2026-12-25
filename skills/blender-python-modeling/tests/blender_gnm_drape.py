"""Blender background test. No GNM weights, project assets or fixed rig names."""
from pathlib import Path
import sys
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gnm_drape as drape
from gnm_drape_checks import Surface, sample


bpy.ops.object.armature_add()
rig = bpy.context.object
rig.data.bones[0].name = "donor"
bpy.ops.mesh.primitive_cube_add(size=1.)
cloth = bpy.context.object
cloth.modifiers.new("Skin", "ARMATURE").object = rig
cloth.vertex_groups.new(name="donor").add(list(range(8)), 1., "REPLACE")
cloth.vertex_groups.new(name="pin").add([0], .75, "REPLACE")
cloth.shape_key_add(name="Basis")
cloth.shape_key_add(name="blink").data[7].co.z += .01
helper = drape.Helper("cuff", "donor", Vector(), lambda point, w: .4)
mask = {cloth: lambda v, p, w: ["cuff"] if v.index < 4 else []}

for bad in ([helper, helper], []):
    try:
        drape.bind(rig, bad, mask)
    except ValueError:
        pass
    else:
        raise AssertionError("Missing preflight rejection")
try:
    drape.bind(rig, [helper], {cloth: lambda *args: []})
except ValueError:
    assert "cuff" not in rig.data.bones
else:
    raise AssertionError("Unweighted helper")

assert drape.bind(rig, [helper], mask) == {"cuff": 4}
assert cloth.vertex_groups["pin"].weight(0) == .75
assert abs(cloth.vertex_groups["donor"].weight(0)-.6) < 1e-6
assert cloth.vertex_groups["donor"].weight(7) == 1.
assert cloth.data.shape_keys.key_blocks["blink"].data[7].co.z > .509
rig.animation_data_create()
rig.animation_data.action = bpy.data.actions.new("Loop")
for f, t in ((0, 0.), (4, 1.), (8, 0.)):
    drape.compress(rig, "cuff", f, t, 15., (0., -.1, 0.))
bpy.context.scene.frame_set(0)
start = Surface(cloth)
bpy.context.scene.frame_set(4)
posed = Surface(cloth)
assert (start.points[0]-posed.points[0]).length > .001
assert (start.points[7]-posed.points[7]).length < 1e-5

# Crossing, adjacent and separated triangles in object-local coordinates.
mesh = bpy.data.meshes.new("Probe")
mesh.from_pydata([(-1,-1,0), (1,-1,0), (0,1,0), (0,0,-1), (0,0,1),
                  (.2,0,0), (2,0,0)], [], [(0,1,2),(3,4,5),(1,6,2)])
probe = bpy.data.objects.new("Probe", mesh)
bpy.context.collection.objects.link(probe)
bpy.context.view_layer.update()
assert Surface(probe).overlaps() == {(0, 1)}
probe.location.x = 5
regions = {"test": (probe, None), "body": (cloth, None)}
hits = sample([0, 2.5, 8], regions, [("test", "body")])
assert all(not row["test", "body"] for row in hits.values())
assert bpy.context.scene.frame_current == 4
assert min(Surface(probe).distances(Surface(cloth), [0, 1])) > 3
rig.animation_data.action = bpy.data.actions.new("Swing")
for f, phase in ((0, 0.), (4, 1.57), (8, 6.283185307179586)):
    drape.swing(rig, f, phase, 1, cuff="cuff", walk=True)
rotations = []
for frame in (0, 4, 8):
    bpy.context.scene.frame_set(frame)
    rotations.append(rig.pose.bones["cuff"].rotation_quaternion.copy())
assert rotations[0].rotation_difference(rotations[1]).angle > .01
assert rotations[0].rotation_difference(rotations[2]).angle < .001
print("PASS garment masks, deform keys, world space, self hits and frame restore")
