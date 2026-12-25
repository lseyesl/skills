"""Offline Blender regression for generated costume handling."""
import json
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from domain_checks import inspect_weights
from gnm_triposg import contact_counts, islands, sleeve_copy


def check_template():
    path = Path(__file__).resolve().parents[1] / "templates/triposg-part.json"
    workflow = json.loads(path.read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in workflow["nodes"]}
    assert len(nodes) == len(workflow["nodes"]) == 7
    routes = set()
    for link, src, slot, dst, port, kind in workflow["links"]:
        output = nodes[src]["outputs"][slot]
        target = nodes[dst]["inputs"][port]
        assert output["type"] == kind == target["type"]
        assert link in output["links"] and target["link"] == link
        routes.add((nodes[src]["type"], slot, nodes[dst]["type"], target["name"]))
    assert routes == {
        ("LoadImage", 0, "TripoSGPrepareImage", "image"),
        ("LoadImage", 1, "InvertMask", "mask"),
        ("InvertMask", 0, "TripoSGPrepareImage", "mask"),
        ("TripoSGModelLoader", 0, "TripoSGInference", "model"),
        ("TripoSGPrepareImage", 0, "TripoSGInference", "image"),
        ("TripoSGInference", 0, "TrimeshToMESH", "trimesh"),
        ("TrimeshToMESH", 0, "SaveGLB", "mesh"),
    }


def reject(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("Invalid input accepted")


check_template()
scene = bpy.context.scene
mesh = bpy.data.meshes.new("Generated")
mesh.from_pydata([(1, 0, 0), (2, 0, 0), (3, 1, 0), (3, 2, 0),
                  (-1, 0, 0), (-2, 1, 0)], [], [(0, 1, 2), (1, 3, 2), (0, 4, 5)])
shirt = bpy.data.objects.new("Shirt", mesh)
scene.collection.objects.link(shirt)
summary = islands(mesh)
assert summary["face_ids"] == [[0, 1], [2]] and summary["largest_fraction"] == 2/3
reject(lambda: islands(bpy.data.meshes.new("Empty")))
bpy.ops.object.armature_add(enter_editmode=True, location=(3, 0, 0))
rig = bpy.context.object
rig.data.edit_bones[0].name = "root"
sides = {}
for side, sign in (("L", 1), ("R", -1)):
    names = [side + str(i) for i in range(1, 4)]
    sides[side] = names
    for i, name in enumerate(names, 1):
        bone = rig.data.edit_bones.new(name)
        bone.head = (i*sign, 0, 0)
        bone.tail = ((i+1)*sign, 0, 0)
bpy.ops.object.mode_set(mode="OBJECT")
shirt.location.x = 3
bpy.context.view_layer.update()
left = shirt.vertex_groups.new(name="L")
left.add([0, 1, 2, 3], 1, "REPLACE")
right = shirt.vertex_groups.new(name="R")
right.add([4, 5], 1, "REPLACE")
lock = shirt.vertex_groups.new(name="sash")


def trial():
    return sleeve_copy(shirt, rig, torso="root", sides=sides, protected="sash", blend=.25)


reject(trial)
lock.add([3], 1, "REPLACE")
right.add([1], .1, "REPLACE")
reject(trial)
right.remove([1])
out = trial()
scene.collection.objects.link(out)
assert len(shirt.vertex_groups) == 3 and not shirt.modifiers and shirt.data != out.data
assert not any(inspect_weights(out, 3)["issues"].values())
for group, index, expected in [("L1", 0, 1), ("L2", 1, .5), ("L2", 2, 1),
                               ("root", 3, 1), ("R1", 4, 1), ("R2", 5, .5)]:
    assert abs(out.vertex_groups[group].weight(index)-expected) < 1e-6

bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0))
cloth = bpy.context.object
bpy.ops.mesh.primitive_cube_add(location=(.5, .5, .5))
body = bpy.context.object
visible = body.vertex_groups.new(name="visible")
visible.add([v.index for v in body.data.vertices if v.co.x < 0], 1, "REPLACE")
mask = body.modifiers.new("Coverage", "MASK")
mask.vertex_group = visible.name
body.keyframe_insert(data_path="location", frame=1)
body.location.x = 4
body.keyframe_insert(data_path="location", frame=3)
scene.frame_set(2, subframe=.25)
rows = contact_counts([1, 3], cloth, [body])
assert rows[0]["garment_faces"][body.name] > 0 and rows[1]["garment_faces"][body.name] == 0
visible.remove(list(range(8)))
reject(lambda: contact_counts([1], cloth, [body]))
assert scene.frame_current == 2 and scene.frame_subframe == .25
print("GNM_TRIPOSG_OK")
