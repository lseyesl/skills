"""Add authored facial beats and delayed secondary FK rotation on a clean copy."""

import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Quaternion, Vector


def clean(owner):
    data = owner.animation_data
    if data and (data.action or data.drivers or data.nla_tracks):
        raise ValueError("Existing animation on layer owner: " + owner.name)


def apply(scene, spec):
    frames = range(scene.frame_start, scene.frame_end + 1)
    # Read source channels before animating any accessory.
    tracks = []
    used = set()
    for strand in spec.get("follow", []):
        target = scene.objects[strand["object"]]
        clean(target)
        if target.name in used or target.constraints or target.rigid_body:
            raise ValueError("Need a unique free pivot")
        used.add(target.name)
        arm = scene.objects[strand["armature"]]
        parent = arm.pose.bones[strand["bone"]]
        axis = Vector(strand["axis"])
        gain, limit, delay = strand["gain"], strand["limit_deg"], strand["delay"]
        if (
            len(axis) != 3
            or not axis.length
            or not 0 < limit <= 45
            or not 0 < gain <= 2
            or type(delay) is not int
            or not 1 <= delay < len(frames)
        ):
            raise ValueError("Invalid follow parameters")
        axis.normalize()
        samples = []
        for f in frames:
            scene.frame_set(f)
            samples.append(parent.matrix.to_quaternion())
        rest = target.matrix_basis.to_quaternion()
        tracks.append((target, rest, samples, axis, gain, math.radians(limit), delay))
    for mesh in spec.get("faces", []):
        keys = scene.objects[mesh["object"]].data.shape_keys
        if keys is None or not keys.use_relative:
            raise ValueError("Need relative shape keys")
        clean(keys)
        for name, beats in mesh["keys"].items():
            key = keys.key_blocks[name]
            if not beats or key == keys.reference_key:
                raise ValueError("Missing expression beats or invalid key")
            previous = scene.frame_start - 1
            for f, value in beats:
                if not (
                    type(f) is int
                    and f in frames
                    and previous < f
                    and key.slider_min <= value <= key.slider_max
                ):
                    raise ValueError("Invalid expression sample")
                key.value = value
                key.keyframe_insert("value", frame=f)
                previous = f
    for target, rest, samples, axis, gain, limit, delay in tracks:
        target.rotation_mode = "QUATERNION"
        for i, f in enumerate(frames):
            delta = samples[i].rotation_difference(samples[max(0, i - delay)])
            if delta.w < 0:
                delta.negate()
            angle = max(-limit, min(limit, delta.to_exponential_map().dot(axis) * gain))
            target.rotation_quaternion = rest @ Quaternion(axis, angle)
            target.keyframe_insert("rotation_quaternion", frame=f)
    if not tracks and not spec.get("faces"):
        raise ValueError("No layers requested")
    scene.frame_set(scene.frame_start)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if args.output.exists() or args.output.suffix != ".blend":
        p.error("Supply a new .blend path")
    apply(bpy.context.scene, json.loads(args.plan.read_text()))
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()))
