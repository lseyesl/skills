"""Stationary FK wave correction. Never used by read-only checks."""
import math

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from screen_motion import bounds


def pose(bone, direction):
    delta = (bone.tail - bone.head).rotation_difference(direction)
    matrix = bone.matrix.copy()
    goal = delta.to_matrix().to_4x4() @ matrix
    goal.translation = matrix.translation
    bone.matrix = goal
    bpy.context.view_layer.update()


def plant(chain, target, pole):
    top, low, foot = chain
    delta = target.translation - top.head
    a, b = top.length, low.length
    if not abs(a - b) < delta.length <= a + b + 1e-6:
        raise ValueError("Unreachable ankle, revise pelvis or stance")
    n = delta.normalized()
    perp = pole - n * pole.dot(n)
    if perp.length < 1e-6:
        raise ValueError("Degenerate knee pole")
    along = (a * a - b * b + delta.length_squared) / (2 * delta.length)
    pose(top, n * along + perp.normalized() * math.sqrt(max(0, a * a - along * along)))
    pose(low, target.translation - low.head)
    foot.matrix = target
    bpy.context.view_layer.update()


def resolve(plan):
    scene = bpy.context.scene
    arm = scene.objects[plan["armature"]]
    if (
        not scene.camera
        or arm.type != "ARMATURE"
        or not arm.animation_data
        or not arm.animation_data.action
        or not arm.matrix_world.is_identity
    ):
        raise ValueError("Need camera, active Action and applied armature transforms")
    side = plan["side"]
    if side not in ("Right", "Left"):
        raise ValueError("Expected anatomical Right or Left")
    bones = arm.pose.bones

    def bone(role):
        return bones[plan.get("mapping", {}).get(role, role)]

    def chain(prefix, roles):
        a, b, c = [bone(prefix + r) for r in roles]
        if b.parent != a or c.parent != b or not b.bone.use_connect or not c.bone.use_connect:
            raise ValueError("Need direct connected FK chain")
        return a, b, c

    legs = [chain(s, ("UpperLeg", "LowerLeg", "Foot")) for s in ("Left", "Right")]
    hand = chain(side, ("UpperArm", "LowerArm", "Hand"))
    return scene, arm, legs, hand


def fit(plan, dest):
    scene, arm, legs, hand = resolve(plan)
    start, first, last, end = plan["wave"]
    frames = range(scene.frame_start, scene.frame_end + 1)
    if not scene.frame_start <= start < first < last < end <= scene.frame_end:
        raise ValueError("Need anticipation, action and recovery within scene")
    tracks = arm.animation_data
    if any(not t.mute for t in tracks.nla_tracks) or tracks.drivers:
        raise ValueError("Isolate drivers and NLA before fitting")
    changed = [*hand, *(b for leg in legs for b in leg)]
    for b in changed:
        if b.constraints or any(b.lock_rotation) or b.rotation_mode != "QUATERNION":
            raise ValueError("Require writable quaternion FK: " + b.name)
    if any(abs(v - 1) > 1e-5 for bone in changed for v in bone.scale):
        raise ValueError("Apply FK bone scale before fitting")
    if tracks.action.users > 1:
        tracks.action = tracks.action.copy()
    outward = Vector((-1 if plan["side"] == "Right" else 1, 0, 0))
    front = Vector((0, -1, 0))
    up = Vector((0, 0, 1))
    if (hand[0].head - legs[0][0].head).dot(outward) <= 0:
        raise ValueError("Check orientation and side")
    # Freeze all source samples before inserting any keys.
    source = {}
    for f in frames:
        scene.frame_set(f)
        source[f] = (hand[2].head.dot(outward), [(b, b.rotation_quaternion.copy()) for b in changed])
    samples = [source[f][0] for f in range(first, last + 1)]
    span = max(samples) - min(samples)
    reach = sum(b.length for b in hand)
    if span < 0.01 * reach:
        raise ValueError("No readable lateral wrist motion")
    scene.frame_set(first)
    face = bounds(scene, plan["face"])
    palm = bounds(scene, plan["palm"])
    if scene.camera.data.type != "ORTHO":
        raise ValueError("Auto-fit requires orthographic camera")
    width = scene.render.resolution_x * scene.render.resolution_percentage / 100
    radius = (face[1] - face[0] + palm[1] - palm[0] + 2 * plan["gap_px"]) / 2
    projected = world_to_camera_view(scene, scene.camera, hand[0].head)
    lateral = world_to_camera_view(scene, scene.camera, hand[0].head + outward)
    pixels = abs(lateral.x - projected.x) * width
    if pixels < 1:
        raise ValueError("Use a frontal view")
    clearance = (radius - abs(projected.x * width - (face[0] + face[1]) / 2)) / pixels
    bias = max(0.45, min(2.0, 0.55 + 1.7 * (clearance - hand[0].length) / hand[1].length))
    targets = [leg[2].bone.matrix_local.copy() for leg in legs]
    previous = {}
    for f in frames:
        scene.frame_set(f)
        for b, q in source[f][1]:
            b.rotation_quaternion = q
        bpy.context.view_layer.update()
        for leg, target in zip(legs, targets):
            plant(leg, target, front)
        t = min(1, max(0, min((f - start) / (first - start), (end - f) / (end - last))))
        u = t * t * (3 - 2 * t)
        if u:
            sway = 2 * (source[min(last, max(first, f))][0] - min(samples)) / span - 1
            for b, d in zip(
                hand,
                [
                    outward + 0.32 * front + 0.14 * up,
                    (bias + 0.50 * sway) * outward + 0.4 * front + 0.93 * up,
                    (0.6 + 0.7 * sway) * outward + 0.1 * front + up,
                ],
            ):
                pose(b, (b.tail - b.head).normalized().lerp(d.normalized(), u))
        for b in changed:
            q = b.rotation_quaternion.copy()
            if b.name in previous and previous[b.name].dot(q) < 0:
                q.negate()
            previous[b.name] = q
            b.rotation_quaternion = q
            b.keyframe_insert("rotation_quaternion", frame=f)
    scene.frame_set(scene.frame_start)
    bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=True)
    return dict(
        arm_length=reach,
        leg_lengths=[a.length + b.length for a, b, _ in legs],
        clearance=clearance,
        bias=bias,
        source_span=span,
    )
