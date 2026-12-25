"""Import trusted gnm_body.py output in a disposable background Blender process."""
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from character_asset_output import new_output_path, save_new_blend
from gnm_keys import axes

C = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))


def make_body(data):
    mesh = bpy.data.meshes.new("Body")
    mesh.from_pydata(axes(data["bind"]).tolist(), [], data["quads"].tolist())
    mesh.update()
    if mesh.validate():
        raise ValueError("Invalid original topology")
    uv = mesh.uv_layers.new(name="UDIM")
    uv.data.foreach_set("uv", data["uv"].astype("f").ravel())
    obj = bpy.data.objects.new("Body", mesh)
    bpy.context.collection.objects.link(obj)
    for name, indices in json.loads(str(data["groups"])).items():
        obj.vertex_groups.new(name="region." + name).add(indices, 1, "REPLACE")
    obj["gnm_body_sha256"] = str(data["source"])
    obj["gnm_parameters"] = json.dumps(json.loads(str(data["config"])).get("identity", {}))
    return obj


def add_twist(rig, bone, source, axis, factor):
    """Use the source quaternion projected on the followed bone's rest axis."""
    bone.rotation_mode = "XYZ"
    driver = bone.driver_add("rotation_euler", 1).driver
    vec = source.bone.matrix_local.to_3x3().transposed() @ axis
    for index, letter in enumerate("wxyz"):
        var = driver.variables.new()
        var.name = letter
        var.type = "SINGLE_PROP"
        var.targets[0].id = rig
        var.targets[0].data_path = source.path_from_id("rotation_quaternion") + f"[{index}]"
    driver.expression = f"{2*factor}*atan2(x*({vec.x})+y*({vec.y})+z*({vec.z}),w)"


def make_rig(data, obj):
    names = data["names"].tolist()
    parents, follow, drivers = data["parents"], data["follow"], data["drivers"]
    fractions = data["fractions"]
    pos = [Vector(v) for v in axes(data["joints"])]
    directions = [Vector(v) for v in axes(data["axes"])]
    count = len(parents)
    if count != 64 or len(names) != 88 or not np.array_equal(follow[:count], np.arange(count)):
        raise ValueError("Unsupported V4 joint layout")
    # Four self-driven joints need separate full FK and untwisted skin transforms.
    deform = [("DEF." if i < count and drivers[i] >= 0 else "") + n for i, n in enumerate(names)]
    arm = bpy.data.armatures.new("GNM Body V4")
    rig = bpy.data.objects.new("GNM Rig", arm)
    bpy.context.collection.objects.link(rig)
    rig.show_in_front = True
    arm.display_type = "STICK"
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    controls = arm.collections.new("Controls")
    markers = arm.collections.new("Fingertip markers")
    helpers = arm.collections.new("Twist and deformation")
    bpy.ops.object.mode_set(mode="EDIT")
    for i, name in enumerate(names[:count]):
        bone = arm.edit_bones.new(name)
        bone.head = pos[i]
        children = np.flatnonzero(parents == i)
        tail = pos[children[0]] if len(children) else pos[i] + directions[i] * .025
        if name == "head":
            tail = pos[i] + Vector((0, 0, .12))
        if name in ("left_hand", "right_hand"):
            tail = pos[names.index(name + "_middle_1")]
        if (tail - pos[i]).length < .001:
            raise ValueError("Collapsed bone: " + name)
        bone.tail = tail
        if parents[i] >= 0:
            bone.parent = arm.edit_bones[names[parents[i]]]
        marker = "_hand_" in name and name.endswith("_4")
        bone.use_deform = not marker and deform[i] == name
        (markers if marker else controls).assign(bone)
    for i in np.flatnonzero(drivers >= 0):
        j = follow[i]
        bone = arm.edit_bones.new(deform[i])
        bone.head = pos[j]
        bone.tail = pos[j] + directions[j] * .08
        bone.parent = arm.edit_bones[names[j]]
        helpers.assign(bone)
    bpy.ops.object.mode_set(mode="OBJECT")
    helpers.is_visible = False
    markers.is_visible = False
    for i in np.flatnonzero(drivers >= 0):
        j, k = follow[i], drivers[i]
        add_twist(rig, rig.pose.bones[deform[i]], rig.pose.bones[names[k]], directions[j],
                  float(fractions[i]) - int(j == k))
    for name, row in zip(deform, data["weights"], strict=True):
        group = obj.vertex_groups.new(name=name)
        for v in np.flatnonzero(row):
            group.add([int(v)], float(row[v]), "REPLACE")
    mod = obj.modifiers.new("GNM LBS", "ARMATURE")
    mod.object = rig
    mod.use_deform_preserve_volume = False
    obj.parent = rig
    return rig, deform


def track(rotations, local, name, twist_axis):
    """Choose a continuous FK branch without changing the signed GNM twist."""
    previous = None
    last_twist = None
    for frame, rotation in enumerate(rotations, 1):
        v = local @ Vector(rotation)
        angle = v.length
        # Keep the sign of cos(angle/2) even outside the principal angle range.
        q = Quaternion((math.cos(angle/2), *(v.normalized() * math.sin(angle/2))))
        if twist_axis is not None:
            projection = Vector(q[1:]).dot(twist_axis)
            twist = 2 * math.atan2(projection, q.w)
            # Flipping q would change fractional twist by a full turn before scaling.
            if (math.hypot(projection, q.w) < 1e-6
                    or (previous is not None and previous.dot(q) < 0)
                    or (last_twist is not None and abs(twist - last_twist) > math.pi)):
                raise ValueError(f"Ambiguous twist on {name} at frame {frame}. "
                                 "Unwrap the source axis angles or add intermediate poses.")
            last_twist = twist
        elif previous is not None and previous.dot(q) < 0:
            q.negate()
        yield q
        previous = q


def animate(data, rig):
    scene = bpy.context.scene
    rot, offsets = data["rotations"], data["offsets"]
    scene.frame_start, scene.frame_end = 1, len(rot)
    scene.render.fps = int(data["fps"])
    twist_axes = {int(k): Vector(data["axes"][j])
                  for j, k in zip(data["follow"], data["drivers"]) if k >= 0}
    for i, name in enumerate(data["names"][:64]):
        bone = rig.pose.bones[str(name)]
        bone.rotation_mode = "QUATERNION"
        local = bone.bone.matrix_local.to_3x3().transposed() @ C
        if np.any(rot[:, i]):
            if "_hand_" in name and name.endswith("_4"):
                raise ValueError(f"Cannot animate fingertip marker {name}")
            axis = local @ twist_axes[i] if i in twist_axes else None
            for f, q in enumerate(track(rot[:, i], local, name, axis), 1):
                bone.rotation_quaternion = q
                bone.keyframe_insert(data_path="rotation_quaternion", frame=f, group=bone.name)
        if i == 0 and np.any(offsets):
            for f, t in enumerate(offsets, 1):
                bone.location = local @ Vector(t)
                bone.keyframe_insert(data_path="location", frame=f, group=bone.name)
    if rig.animation_data.action:
        action = rig.animation_data.action
        action.name = "GNM Body motion"
        curves = (action.layers[0].strips[0].channelbag(rig.animation_data.action_slot).fcurves
                  if hasattr(action, "layers") else action.fcurves)
        for curve in curves:
            for key in curve.keyframe_points:
                key.interpolation = "LINEAR"
    scene.frame_set(1)


def verify(data, deform):
    obj = bpy.data.objects["Body"]
    rig = bpy.data.objects["GNM Rig"]
    mesh = obj.data
    if len(rig.data.bones) != 92 or len(rig.animation_data.drivers) != 28:
        raise ValueError("Incomplete controls or drivers")
    if not np.array_equal([list(p.vertices) for p in mesh.polygons], data["quads"]):
        raise ValueError("Quad indices changed")
    uv = np.empty(len(mesh.loops) * 2, "f")
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    np.testing.assert_allclose(uv, data["uv"].ravel(), atol=1e-6, rtol=0)
    weights = data["weights"]
    back = np.zeros_like(weights)
    lookup = {obj.vertex_groups[n].index: i for i, n in enumerate(deform)}
    for v in mesh.vertices:
        for g in v.groups:
            if g.group in lookup:
                back[lookup[g.group], v.index] = g.weight
    np.testing.assert_allclose(back, weights, atol=1e-6, rtol=0)
    np.testing.assert_allclose(back.sum(0), 1, atol=1e-6, rtol=0)
    markers = rig.data.collections["Fingertip markers"].bones
    if len(markers) != 10 or any(b.use_deform or b.children or back[deform.index(b.name)].any()
                                 for b in markers):
        raise ValueError("Unexpected fingertip marker layout")
    errors = []
    for f, expected in enumerate(data["expected"], 1):
        bpy.context.scene.frame_set(f)
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        coords = np.empty(expected.size, "f")
        ev.data.vertices.foreach_get("co", coords)
        delta = np.linalg.norm(coords.reshape(-1, 3) - axes(expected), axis=1)
        errors.append(float(delta.max() * 1000))
    # Check interpolation on the saved Action, including the evaluated twist helpers.
    pose = rig.pose.bones
    def sample(frame, subframe=0.0):
        bpy.context.scene.frame_set(frame, subframe=subframe)
        return [b.matrix_basis.to_quaternion() for b in pose]

    start = sample(1)
    for frame in range(1, len(errors)):
        middle = sample(frame, 0.5)
        end = sample(frame + 1)
        for bone, a, b, c in zip(pose, start, middle, end):
            # A midpoint must not take a longer arc than the complete step.
            if min(abs(a.dot(b)), abs(b.dot(c))) + 1e-5 < abs(a.dot(c)):
                raise ValueError(f"Rotation flip on {bone.name} at frame {frame}.5")
        start = end
    if not all(d.driver.is_valid for d in rig.animation_data.drivers):
        raise ValueError("Invalid twist driver")
    return dict(blender=bpy.app.version_string, midpoints=len(errors)-1, max_mm=max(errors), frame_max_mm=errors,
                weight_error=float(np.max(abs(back - weights))), quads=len(mesh.polygons),
                vertices_over_four=int(np.sum((back > 0).sum(0) > 4)),
                max_influences=int((back > 0).sum(0).max()))


def main(source, dest):
    dest = new_output_path(dest)
    report = new_output_path(dest.with_suffix(".check.json"))
    if not bpy.app.background or dest.suffix != ".blend":
        raise ValueError("Use background Blender and a new .blend and report path")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with np.load(source, allow_pickle=False) as data:
        obj = make_body(data)
        rig, deform = make_rig(data, obj)
        animate(data, rig)
        for area in bpy.context.screen.areas:
            if area.type == "VIEW_3D":
                view = area.spaces.active.region_3d
                view.view_location = obj.dimensions.z * Vector((0, 0, .5))
                view.view_distance = 2.5
                view.view_rotation = Quaternion((1, 0, 0), np.pi / 2)
                view.view_perspective = "ORTHO"
        save_new_blend(dest)
        bpy.ops.wm.open_mainfile(filepath=str(dest), use_scripts=False, load_ui=False)
        stats = verify(data, deform)
    stats["passed"] = stats["max_mm"] < .01
    with report.open("x", encoding="utf-8") as file:
        json.dump(stats, file, indent=2, allow_nan=False)
    if not stats["passed"]:
        raise ValueError("Pose error exceeds tolerance, inspect " + str(report))


if __name__ == "__main__":
    main(*(Path(arg) for arg in sys.argv[sys.argv.index("--") + 1:]))
