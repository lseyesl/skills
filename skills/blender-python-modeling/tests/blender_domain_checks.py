"""Isolated synthetic fixtures calibrate diagnostics, not production visual quality."""
import bpy
import json
import math
from pathlib import Path
import sys
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from domain_checks import inspect_weights, rolling_error
from check_rig_deformation import component, inspect
from character_rig import build_rig
out=Path(sys.argv[sys.argv.index('--')+1]);out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh=bpy.data.meshes.new('fixture_mesh')
mesh.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,1,0)],[],[(0,1,2,3)])
obj=bpy.data.objects.new('fixture_hand_patch',mesh);bpy.context.collection.objects.link(obj)
arm=bpy.data.armatures.new('fixture_armature');rig=bpy.data.objects.new('fixture_rig',arm);bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active=rig;rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT');bone=arm.edit_bones.new('joint');bone.head=(0,0,0);bone.tail=(0,1,0);bpy.ops.object.mode_set(mode='OBJECT')
group=obj.vertex_groups.new(name='joint');group.add([0,1,2,3],1,'REPLACE')
mod=obj.modifiers.new('armature','ARMATURE');mod.object=rig;obj.parent=rig
bpy.context.scene.frame_end=12
assert not any(inspect_weights(obj,4)['issues'].values())
group.remove([0]);assert inspect_weights(obj,4)['issues']['unweighted']==[0]
group.add([0],1,'REPLACE')
rig.pose.bones['joint'].rotation_mode='XYZ'
rig.pose.bones['joint'].rotation_euler.z=0;rig.keyframe_insert(data_path='pose.bones["joint"].rotation_euler',frame=1)
rig.pose.bones['joint'].rotation_euler.z=0.4;rig.keyframe_insert(data_path='pose.bones["joint"].rotation_euler',frame=12)
bpy.context.scene.frame_set(1);bpy.context.view_layer.update()
rest=[(obj.matrix_world@v.co).copy() for v in obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices]
bpy.context.scene.frame_set(12);bpy.context.view_layer.update()
posed=[(obj.matrix_world@v.co).copy() for v in obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices]
assert any((a-b).length>0.01 for a,b in zip(rest,posed))
# Correct pivot versus displaced pivot: geometry-center orbit distinguishes eccentricity.
from mathutils import Matrix
center=Vector((0,0,0));offset=Vector((0.2,0,0));rot=Matrix.Rotation(math.pi,3,'Z')
assert (rot@center-center).length<1e-6
assert (rot@offset-offset).length>0.3
assert rolling_error(2*math.pi,1,2*math.pi,1e-6)['passed']
assert not rolling_error(2*math.pi,1,math.pi,1e-6)['passed']
bpy.context.scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str(out/'synthetic-binding.blend'))
bpy.ops.export_scene.gltf(filepath=str(out/'synthetic-binding.glb'),export_format='GLB',export_animations=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(out/'synthetic-binding.glb'))
loaded=[o for o in bpy.context.scene.objects if o.type=='MESH'];assert loaded
assert any(m.type=='ARMATURE' and m.object for o in loaded for m in o.modifiers)
assert len(bpy.data.actions)>0
bpy.context.scene.frame_set(12);bpy.context.view_layer.update()
roundtrip=[(o.matrix_world@v.co).copy() for o in loaded for v in o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices]
assert all(min((v-w).length for w in roundtrip)<1e-4 for v in posed), 'Animated evaluated geometry changed after GLB reload'

# A closed limb, a second disconnected piece, a cover, and a keyed exposure.
bpy.ops.wm.read_factory_settings(use_empty=True)

bpy.ops.mesh.primitive_cube_add(size=.4, location=(0, .5, 0))
limb = bpy.context.object
limb.name = "Limb"
rig = build_rig(bpy.context.scene, "Review Rig", [
    {"name": "limb", "head": (0, 0, 0), "tail": (0, 1, 0)},
    {"name": "offset", "head": (.1, 0, 0), "tail": (.1, 1, 0)},
], {limb: [{"limb": 1}] * 8})
limb.vertex_groups["limb"].add([0], .5, "REPLACE")
limb.vertex_groups["offset"].add([0], .5, "REPLACE")
limb.vertex_groups.new(name="Review Region").add(range(8), 1, "REPLACE")
disconnected = bpy.data.meshes.new("Disconnected Region")
disconnected.from_pydata([(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)], [(0, 1), (2, 3)], [])
assert component(disconnected, {0, 1, 2, 3}, [0]) == {0, 1}

bpy.ops.mesh.primitive_cube_add(size=.5, location=(0, .5, 0))
cover = bpy.context.object
cover.name = "Cover"
limb.keyframe_insert("location", frame=1)
limb.location.z = .12
limb.keyframe_insert("location", frame=3)
scene = bpy.context.scene
scene.frame_set(2, subframe=.25)
checks = {
    "rig": rig.name, "pose": "POSE", "frames": [1, 3],
    "sections": [
        {"id": "centered", "mesh": limb.name, "bone": "limb", "side": "L",
         "fractions": [.5], "search_radius": .5, "max_offset_ratio": .35},
        {"id": "offset", "mesh": limb.name, "bone": "offset", "side": "L",
         "fractions": [.5], "search_radius": .5, "max_offset_ratio": .35},
        {"id": "too-short", "mesh": limb.name, "bone": "limb",
         "fractions": [.5], "search_radius": .05, "max_offset_ratio": .35},
    ],
    "weights": [{"id": "spill", "mesh": limb.name, "region_group": "Review Region",
                 "seeds": [0], "forbidden_bones": ["offset"], "max_forbidden_weight": .01}],
    "layers": [{"id": "layer", "inner": limb.name, "outer": cover.name,
                "center": [0, .5, 0], "axes": [[1, 0, 0], [0, 1, 0]],
                "size": [.3, .3], "depth": 1, "grid": [5, 5],
                "min_overlap_samples": 25, "max_penetration": .01}],
}
review_dir = out / "rig-review"
review = inspect(checks, review_dir)
assert scene.frame_current == 2 and abs(scene.frame_subframe - .25) < 1e-6
assert rig.data.pose_position == "POSE"
assert len(review["frames"]) == 3
frame_one = review["frames"][0]["checks"]
assert all(row["status"] == "passed" for row in frame_one if row["id"] == "centered")
assert any(row["status"] == "failed" and row["reason"] == "section_offset"
           for row in frame_one if row["id"] == "offset")
assert any(row["status"] == "insufficient" for row in frame_one if row["id"] == "too-short")
assert frame_one[-1]["status"] == "passed"
assert review["frames"][-1]["checks"][-1]["status"] == "failed"
assert review["weight_checks"][0]["checked"] == 8
assert [r["vertex"] for r in review["weight_checks"][0]["findings"]] == [0]
assert (review_dir / review["frames"][-1]["diagrams"][0]).is_file()
assert (review_dir / review["weight_diagrams"][0]).is_file()
target = inspect({
    "rig": rig.name, "pose": "REST", "frames": [1, 1],
    "joint_targets": [{"id": "landmark", "bone": "offset", "point": [0, 0, 0], "max_error": .03}],
}, out / "joint-review")
assert target["frames"][0]["checks"][0]["status"] == "failed"
assert rig.data.pose_position == "POSE"

report={'passed':True,'blender':bpy.app.version_string,'scope':'synthetic weight/pose/pivot/rolling/export smoke only','production_visual_acceptance':'not-run','baseline_4_5':bpy.app.version>=(4,5,0)}
(out/'domain-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print('DOMAIN_FIXTURES_OK',report)
