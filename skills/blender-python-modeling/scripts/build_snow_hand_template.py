"""Derive the standalone Snow right-hand template from the official 4.2 scene.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python scripts/build_snow_hand_template.py -- SOURCE.blend OUTPUT.blend
"""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from character_asset_output import new_output_path, save_new_blend


SOURCE_SHA256 = "80fd0a81bca90f0efdcdcb98422df0e198ae57f4a1c239e13fb795922779b1fc"
SOURCE_URL = "https://studio.blender.org/characters/snow/v4/"
WRIST = "DEF-Wrist.L"
FOREARM = "DEF-Forearm_2.L"
MIDDLE = "DEF-Finger_Middle1.L"
INDEX = "DEF-Finger_Index1.L"
PINKY = "DEF-Finger_Pinky1.L"
LOCAL_REFLECTION = Matrix.Diagonal(Vector((-1, 1, 1, 1)))
SAMPLES = ((1, "Open", "Hand Spread"), (25, "Fist", "Hand Fist"), (50, "Scissors", "Scissors"))
LICENSE = "Snow Rig (CC) Blender Foundation | studio.blender.org"


def coordinates(rig):
    """Put the native left wrist at the origin and mirror into a right hand."""
    bones = rig.data.bones
    origin = rig.matrix_world @ bones[WRIST].head_local
    middle = rig.matrix_world @ bones[MIDDLE].head_local
    distance = (middle - origin).length
    y = (middle - origin).normalized()
    across = rig.matrix_world.to_3x3() @ (bones[INDEX].head_local - bones[PINKY].head_local)
    x = (across - across.dot(y) * y).normalized()
    z = x.cross(y).normalized()
    return LOCAL_REFLECTION @ Matrix((x, y, z)).to_4x4() @ Matrix.Translation(-origin), distance


def extract_topology(source, transform, wrist_margin):
    mesh = source.data
    world_to_hand = transform @ source.matrix_world
    positions = [world_to_hand @ point.co for point in mesh.vertices]
    eligible = {index for index, co in enumerate(positions) if co.y >= -wrist_margin}
    polygons = [poly for poly in mesh.polygons if all(index in eligible for index in poly.vertices)]
    vertices = sorted({index for poly in polygons for index in poly.vertices})
    remap = {old: new for new, old in enumerate(vertices)}
    # The mirrored surface reverses winding. Save each UV by its original loop.
    faces = [tuple(remap[index] for index in reversed(poly.vertices)) for poly in polygons]
    uv_layers = {
        layer.name: [layer.uv[index].vector.copy()
                     for poly in polygons for index in reversed(poly.loop_indices)]
        for layer in mesh.uv_layers
    }
    edge_counts = Counter(tuple(sorted((face[i - 1], index)))
                          for face in faces for i, index in enumerate(face))
    boundary = [edge for edge, uses in edge_counts.items() if uses == 1]
    boundary_vertices = {index for edge in boundary for index in edge}
    if not boundary or set(Counter(index for edge in boundary for index in edge).values()) != {2}:
        raise RuntimeError("The extracted wrist does not have a closed boundary")
    adjacent = {index: [] for index in boundary_vertices}
    for a, b in boundary:
        adjacent[a].append(b)
        adjacent[b].append(a)
    first = min(boundary_vertices)
    walked, current, previous = {first}, adjacent[first][0], first
    while current not in walked:
        walked.add(current)
        previous, current = current, next(index for index in adjacent[current] if index != previous)
    if walked != boundary_vertices or current != first:
        raise RuntimeError("The extracted hand has more than one boundary loop")
    points = [positions[index] for index in vertices]
    seam_y = sum(points[index].y for index in boundary_vertices) / len(boundary_vertices)
    for index in boundary_vertices:
        points[index].y = seam_y
    return vertices, points, faces, uv_layers, boundary_vertices


def weights_for(source, rig, vertices):
    names = {group.index: group.name for group in source.vertex_groups}
    allowed = {name for name in (bone.name for bone in rig.data.bones if bone.use_deform)
               if name in {WRIST, FOREARM} or re.fullmatch(r"DEF-Finger_.+\.L", name)}
    weights = []
    for index in vertices:
        groups = {names[item.group]: item.weight for item in source.data.vertices[index].groups
                  if names[item.group] in allowed and item.weight > 1e-6}
        total = sum(groups.values())
        if not 0.99 <= total <= 1.01:
            raise RuntimeError(f"Unexpected hand weight coverage at source vertex {index}: {total}")
        weights.append({name: weight / total for name, weight in groups.items()})
    return weights


def action_fcurves(action):
    return action.layers[0].strips[0].channelbag(action.slots[0]).fcurves


def scissors_action():
    """Start from Point's open palm curl, keeping its two folded fingers."""
    spread = bpy.data.actions["Hand Spread"]
    scissors = bpy.data.actions["Hand Point"].copy()
    replacements = {(fc.data_path, fc.array_index): fc.evaluate(30)
                    for fc in action_fcurves(spread)}
    for curve in action_fcurves(scissors):
        if curve.data_path.startswith(('pose.bones["FK-Finger_Index', 'pose.bones["FK-Finger_Middle')):
            for key in curve.keyframe_points:
                key.co.y = replacements[(curve.data_path, curve.array_index)]
            curve.update()
    return scissors


def verify_scissors(rest, poses):
    def reach(frame, digit):
        matrices = poses[frame][1]
        name = f"DEF-Finger_{digit}3.L"
        tip = matrices[name] @ Vector((0, rest[name][1], 0))
        return tip.y - matrices[WRIST].translation.y

    if not all(reach(50, digit) > 0.8 * reach(1, digit) for digit in ("Index", "Middle")):
        raise RuntimeError("The scissors sample must extend the index and middle fingers")
    if not all(reach(50, digit) < 0.7 * reach(1, digit) for digit in ("Ring", "Pinky")):
        raise RuntimeError("The scissors sample must retain the folded ring and little fingers")


def capture_source(path):
    if sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the verified Snow v4.2 source blend. See assets/hands/README.md.")
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    source = bpy.data.objects["GEO-snow-body"]
    rig = bpy.data.objects["RIG-Snow"]
    transform, palm_length = coordinates(rig)
    vertices, points, faces, uv, boundary = extract_topology(source, transform, 0.20 * palm_length)
    weights = weights_for(source, rig, vertices)
    names = {name for groups in weights for name in groups}
    # Base cage for the comparison. Preserve Snow's armature and corrective smoothing.
    for modifier in list(source.modifiers):
        if modifier.type in {"MASK", "SUBSURF"}:
            source.modifiers.remove(modifier)
    rest = {}
    for bone in rig.data.bones:
        if bone.name not in names:
            continue
        parent = bone.parent
        while parent and parent.name not in names:
            parent = parent.parent
        parent_name = parent.name if parent else None
        if bone.name == WRIST:
            parent_name = FOREARM
        rest[bone.name] = (transform @ rig.matrix_world @ bone.matrix_local @ LOCAL_REFLECTION,
                           bone.length, parent_name)
    poses = {}
    scissors = scissors_action()
    scene = bpy.context.scene
    for target_frame, label, action_name in SAMPLES:
        action = scissors if label == "Scissors" else bpy.data.actions[action_name]
        rig.animation_data.action = action
        rig.animation_data.action_slot = action.slots[0]
        scene.frame_set(round(action.frame_range[0]))
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated_rig = rig.evaluated_get(depsgraph)
        matrices = {
            name: transform @ evaluated_rig.matrix_world @ evaluated_rig.pose.bones[name].matrix @ LOCAL_REFLECTION
            for name in names
        }
        evaluated = source.evaluated_get(depsgraph)
        positions = [(transform @ evaluated.matrix_world) @ evaluated.data.vertices[index].co
                     for index in vertices]
        # The wrist plane follows the posed hand. Correcting this ring also removes
        # the full rig's forearm bend, which the short template no longer contains.
        axis = (matrices[MIDDLE].translation - matrices[WRIST].translation).normalized()
        plane = sum(positions[index].dot(axis) for index in boundary) / len(boundary)
        for index in boundary:
            positions[index] += axis * (plane - positions[index].dot(axis))
        poses[target_frame] = (label, matrices, positions)
    verify_scissors(rest, poses)
    return points, faces, uv, boundary, weights, rest, poses


def target_name(source_name):
    return source_name.removeprefix("DEF-").removesuffix(".L") + ".R"


def make_hand(points, faces, uv_layers, weights, rest):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    collection = bpy.data.collections.new("Snow Hand.R")
    scene.collection.children.link(collection)
    collection.asset_mark()
    collection.asset_data.description = "Standalone right hand derived from Snow v4.2."
    collection.asset_data.author = "Blender Foundation | Blender Studio"
    collection["source_credit"] = LICENSE
    collection["source_url"] = SOURCE_URL
    collection["license"] = "CC BY 4.0"

    mesh = bpy.data.meshes.new("Snow Hand.R")
    mesh.from_pydata(points, [], faces)
    mesh.update()
    for name, values in uv_layers.items():
        layer = mesh.uv_layers.new(name=name)
        for item, value in zip(layer.uv, values, strict=True):
            item.vector = value
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    hand = bpy.data.objects.new("Snow Hand.R", mesh)
    collection.objects.link(hand)
    for name in rest:
        hand.vertex_groups.new(name=target_name(name))
    for index, groups in enumerate(weights):
        for name, weight in groups.items():
            hand.vertex_groups[target_name(name)].add([index], weight, "REPLACE")

    rig_data = bpy.data.armatures.new("Snow Hand Rig.R")
    rig_data.display_type = "STICK"
    rig = bpy.data.objects.new(rig_data.name, rig_data)
    collection.objects.link(rig)
    rig.show_in_front = True
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for name, (matrix, length, _) in rest.items():
        edit_bone = rig_data.edit_bones.new(target_name(name))
        edit_bone.matrix = matrix
        edit_bone.length = length
    for name, (_, _, parent) in rest.items():
        if parent:
            rig_data.edit_bones[target_name(name)].parent = rig_data.edit_bones[target_name(parent)]
    bpy.ops.object.mode_set(mode="OBJECT")
    hand.parent = rig
    modifier = hand.modifiers.new("Snow skin", "ARMATURE")
    modifier.object = rig
    modifier.use_deform_preserve_volume = True
    return scene, hand, rig


def apply_pose(rig, matrices):
    # Convert desired armature-space transforms to each FK bone's relative basis.
    for source_name, matrix in matrices.items():
        bone = rig.pose.bones[target_name(source_name)]
        parent = bone.parent
        if parent is None:
            basis = bone.bone.convert_local_to_pose(matrix, bone.bone.matrix_local, invert=True)
        else:
            source_parent = "DEF-" + parent.name.removesuffix(".R") + ".L"
            basis = bone.bone.convert_local_to_pose(
                matrix, bone.bone.matrix_local, parent_matrix=matrices[source_parent],
                parent_matrix_local=parent.bone.matrix_local, invert=True)
        bone.rotation_mode = "QUATERNION"
        bone.matrix_basis = basis


def evaluated_vertices(hand):
    bpy.context.view_layer.update()
    evaluated = hand.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [vertex.co.copy() for vertex in evaluated.data.vertices]


def corrective_offsets(hand, bind_points, desired):
    """Invert the effective skinning transform at each point using finite differences."""
    skin = evaluated_vertices(hand)
    columns = []
    step = 0.001
    for axis in range(3):
        delta = Vector((0, 0, 0))
        delta[axis] = step
        for vertex, bind in zip(hand.data.vertices, bind_points, strict=True):
            vertex.co = bind + delta
        hand.data.update()
        columns.append([(point - origin) / step
                        for point, origin in zip(evaluated_vertices(hand), skin, strict=True)])
    for vertex, bind in zip(hand.data.vertices, bind_points, strict=True):
        vertex.co = bind
    hand.data.update()
    result = []
    for index, (point, target) in enumerate(zip(skin, desired, strict=True)):
        skin_matrix = Matrix(tuple(column[index] for column in columns)).transposed()
        result.append(skin_matrix.inverted() @ (target - point))
    return result


def add_poses(scene, hand, rig, points, boundary, poses):
    corrections = {}
    previous_quaternion = {}
    for frame, (label, matrices, desired) in poses.items():
        apply_pose(rig, matrices)
        for bone in rig.pose.bones:
            if bone.name in previous_quaternion:
                quaternion = bone.rotation_quaternion.copy()
                quaternion.make_compatible(previous_quaternion[bone.name])
                bone.rotation_quaternion = quaternion
            previous_quaternion[bone.name] = bone.rotation_quaternion.copy()
            for channel in ("location", "rotation_quaternion", "scale"):
                bone.keyframe_insert(data_path=channel, frame=frame, group=bone.name)
        scene.frame_set(frame)
        corrections[label] = corrective_offsets(hand, points, desired)
        scene.timeline_markers.new(label, frame=frame)

    hand.shape_key_add(name="Basis")
    keys = {}
    for label, offsets in corrections.items():
        key = hand.shape_key_add(name=f"{label} surface")
        for vertex, bind, offset in zip(key.data, points, offsets, strict=True):
            vertex.co = bind + offset
        keys[label] = key
    for frame, (label, _, _) in poses.items():
        for key_label, key in keys.items():
            key.value = float(key_label == label)
            key.keyframe_insert(data_path="value", frame=frame)
    rig.animation_data.action.name = "Snow Hand.R | Open, Fist, Scissors"
    hand.data.shape_keys.animation_data.action.name = "Snow Hand.R | Pose surface corrections"
    for anim in (rig.animation_data, hand.data.shape_keys.animation_data):
        for curve in action_fcurves(anim.action):
            for key in curve.keyframe_points:
                key.interpolation = "LINEAR"

    # Compare native Snow's posed surface away from the deliberately leveled cuff.
    for frame, (label, _, desired) in poses.items():
        scene.frame_set(frame)
        deltas = [(a - b).length for a, b in zip(evaluated_vertices(hand), desired, strict=True)]
        errors = [delta for index, delta in enumerate(deltas) if index not in boundary]
        print(f"{label}: {len(errors)} vertices, max cage delta {max(errors):.6f} m")
        if max(deltas) > 0.0005:
            raise RuntimeError(f"{label} exceeds the 0.5 mm posed cage tolerance")


def add_preview(scene, hand):
    material = bpy.data.materials.new("Neutral clay")
    material.diffuse_color = (0.40, 0.27, 0.20, 1)
    material.use_nodes = True
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = material.diffuse_color
    hand.data.materials.append(material)
    subdiv = hand.modifiers.new("Hand surface", "SUBSURF")
    subdiv.levels = 1
    subdiv.render_levels = 1
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 512
    scene.view_settings.view_transform = "AgX"
    preview = bpy.data.collections.new("Hand preview")
    scene.collection.children.link(preview)
    camera = bpy.data.objects.new("Hand preview", bpy.data.cameras.new("Hand preview"))
    preview.objects.link(camera)
    camera.location = (0, 0.07, 0.7)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 0.43
    scene.camera = camera
    world = bpy.data.worlds.new("Hand preview")
    world.color = (0.18, 0.18, 0.18)
    scene.world = world
    for name, location, energy in (("Key", (-0.25, 0.25, 0.35), 16),
                                   ("Fill", (0.24, 0.08, -0.28), 14),
                                   ("Rim", (0.15, -0.2, 0.25), 6)):
        light = bpy.data.lights.new(name, "AREA")
        light.energy = energy
        light.size = 0.32
        obj = bpy.data.objects.new(name, light)
        preview.objects.link(obj)
        obj.location = location
        obj.rotation_euler = (Vector((0, 0.105, 0)) - obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.unit_settings.system = "METRIC"
    scene.render.fps = 24
    scene.frame_end = SAMPLES[-1][0]
    scene.frame_set(1)
    bpy.context.view_layer.objects.active.select_set(False)
    bpy.context.view_layer.objects.active = hand
    hand.select_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                region = area.spaces.active.region_3d
                region.view_perspective = "ORTHO"
                region.view_rotation = camera.rotation_euler.to_quaternion()
                region.view_location = (0, 0.07, 0)
                region.view_distance = 0.46


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    source = args.source.resolve()
    output = new_output_path(args.output)
    points, faces, uv, boundary, weights, rest, poses = capture_source(source)
    scene, hand, rig = make_hand(points, faces, uv, weights, rest)
    add_poses(scene, hand, rig, points, boundary, poses)
    add_preview(scene, hand)
    credit = bpy.data.texts.new("Source and license")
    credit.use_fake_user = True
    credit.write(f"{LICENSE}\nCC BY 4.0: https://creativecommons.org/licenses/by/4.0/\n"
                 f"{SOURCE_URL}\nSource: snow_v4.2.blend / SHA-256 {SOURCE_SHA256}\n"
                 "Changes: isolated and mirrored left hand, leveled open cuff, retained UV and weights, "
                 "standalone FK rig, baked open and fist, derived scissors and sample surface corrections.\n")
    save_new_blend(output)


if __name__ == "__main__":
    main()
