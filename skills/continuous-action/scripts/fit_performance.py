"""Fit a stationary FK greeting on a copy, then audit the reopened camera take."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector


def digest(path):
    with path.open("rb") as stream:
        return (
            hashlib.file_digest(stream, "sha256").hexdigest()
            if hasattr(hashlib, "file_digest")
            else hashlib.sha256(stream.read()).hexdigest()
        )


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


def bounds(scene, name):
    ob = scene.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
    if ob.type != "MESH" or ob.hide_render or not ob.data.vertices:
        raise ValueError("Missing visible mesh: " + name)
    matrix = ob.matrix_world
    points = [world_to_camera_view(scene, scene.camera, matrix @ v.co) for v in ob.data.vertices]
    if min(p.z for p in points) <= 0:
        raise ValueError("Geometry behind camera")
    scale = scene.render.resolution_percentage / 100
    return [
        min(p.x for p in points) * scene.render.resolution_x * scale,
        max(p.x for p in points) * scene.render.resolution_x * scale,
        min(p.y for p in points) * scene.render.resolution_y * scale,
        max(p.y for p in points) * scene.render.resolution_y * scale,
    ]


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


def audit(plan):
    scene, arm, legs, hand = resolve(plan)
    _, first, last, _ = plan["wave"]
    if not scene.frame_start <= first < last <= scene.frame_end:
        raise ValueError("Invalid review window")
    rows = []
    for f in range(first, last + 1):
        scene.frame_set(f)
        face, palm = [bounds(scene, plan[k]) for k in ("face", "palm")]
        gap = max(face[0] - palm[1], palm[0] - face[1])
        x = (palm[0] + palm[1]) / 2
        w, h = [
            getattr(scene.render, "resolution_" + axis) * scene.render.resolution_percentage / 100
            for axis in "xy"
        ]
        clipped = any(a < 0 or b > w or c < 0 or d > h for a, b, c, d in [face, palm])
        rows.append(dict(frame=f, gap_px=gap, palm_x=x, clipped=clipped))
    span = max(r["palm_x"] for r in rows) - min(r["palm_x"] for r in rows)
    ok = span >= plan["span_px"] and all(r["gap_px"] >= plan["gap_px"] and not r["clipped"] for r in rows)
    return dict(
        status="PASS" if ok else "REVISE",
        samples=rows,
        span_px=span,
        min_gap_px=min(r["gap_px"] for r in rows),
        visual_review="pending",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("--fit", type=Path)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if (
        args.report.suffix != ".json"
        or args.report.exists()
        or (args.fit and (args.fit.exists() or args.fit.suffix != ".blend"))
    ):
        p.error("Use new output paths")
    plan = json.loads(args.plan.read_text())
    if (
        len(plan["wave"]) != 4
        or any(type(f) is not int for f in plan["wave"])
        or sorted(set(plan["wave"])) != plan["wave"]
    ):
        p.error("Expected four increasing frame numbers")
    if not all(math.isfinite(plan[k]) and plan[k] > 0 for k in ("span_px", "gap_px")):
        p.error("Positive thresholds required")
    original = Path(bpy.data.filepath)
    calibration = fit(plan, args.fit.resolve()) if args.fit else None
    if args.fit:
        bpy.ops.wm.open_mainfile(filepath=str(args.fit.resolve()), use_scripts=False)
    result = audit(plan)
    result.update(
        source_sha256=digest(original),
        scene_sha256=digest(Path(bpy.data.filepath)),
        plan_sha256=digest(args.plan),
        calibration=calibration,
    )
    with args.report.open("x") as out:
        json.dump(result, out, indent=2, allow_nan=False)
    if result["status"] != "PASS":
        raise ValueError("Review camera fit before delivery")
