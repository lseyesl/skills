"""Rest-space garment helpers and per-frame baking for a single-user Blender rig."""
from dataclasses import dataclass
from math import isfinite, radians, sin

import bpy
from mathutils import Euler, Vector


@dataclass(frozen=True)
class Helper:
    name: str
    parent: str
    pivot: Vector
    # fraction(point_in_rig_space, original_deform_weights) in [0, 1].
    fraction: object
    # A band takes from all original weights, otherwise only from parent.
    band: bool = False


def ramp(value, start, width):
    if width <= 0:
        raise ValueError("Expected positive falloff width")
    return min(1., max(0., (value-start)/width))


def sleeve(rig, name, forearm, hand, *, start=-.12, end=.85, fade=.38):
    elbow = rig.data.bones[forearm].head_local.copy()
    axis = rig.data.bones[hand].head_local - elbow
    if not axis.length_squared or end <= start:
        raise ValueError("Invalid forearm or sleeve interval")

    def fraction(point, weights):
        u = (point-elbow).dot(axis)/axis.length_squared
        return ramp(u, start, fade)*ramp(end-u, 0., fade)

    return Helper(name, forearm, elbow, fraction)


def hem(rig, name, thigh, shin, depth, *, pivot=.64, offset=(0, 0, 0),
        start=.54, fade=.4):
    hip = rig.data.bones[thigh].head_local
    knee = rig.data.bones[shin].head_local
    joint = hip.lerp(knee, pivot)
    for i, delta in enumerate(offset):
        joint[i] += delta
    return Helper(name, thigh, joint,
                  lambda point, weights: ramp(depth(point), start, fade))


def sash(rig, name, pelvis, depth, front, *, start=-.27, end=.92,
         rise=.48, fall=.68):
    def fraction(point, weights):
        d = depth(point)
        return ramp(d, start, rise)*ramp(end-d, 0., fall)*front(point)

    return Helper(name, pelvis, rig.data.bones[pelvis].head_local.copy(), fraction, True)


def bind(rig, helpers, masks, *, limit=4, tail=(0, 0, -.065)):
    """masks maps mesh objects to (vertex, rig_point, weights) -> helper names.

    Plan all edits first. Keep non-deform vertex groups (masks, simulation pins).
    One band per vertex, then at most one transfer per donor.
    """
    helpers = list(helpers)
    specs = {h.name: h for h in helpers}
    bones = rig.data.bones
    deform = {b.name for b in bones if b.use_deform}
    if (not specs or len(specs) != len(helpers) or limit < 1 or not Vector(tail).length
            or rig.data.users != 1 or bpy.context.mode != 'OBJECT'):
        raise ValueError("Expected unique helpers, object mode and a private armature")
    for h in helpers:
        if (not h.name or len(h.name.encode()) > 63 or h.name in bones
                or h.parent not in deform or not all(map(isfinite, h.pivot))):
            raise ValueError(f"Invalid or duplicate helper {h.name}")
    counts = dict.fromkeys(specs, 0)
    edits = []
    for obj, mask in masks.items():
        groups = obj.vertex_groups
        if (obj.find_armature() != rig or obj.data.users != 1
                or any(name in groups for name in specs)):
            raise ValueError(f"Check binding, shared mesh or existing groups on {obj.name}")
        transform = rig.matrix_world.inverted() @ obj.matrix_world
        for v in obj.data.vertices:
            point = transform @ v.co
            source = {groups[g.group].name: g.weight for g in v.groups
                      if groups[g.group].name in deform}
            selected = [specs[k] for k in mask(v, point, source)]
            if not selected:
                continue
            weights = source.copy()
            used = set()
            for h in sorted(selected, key=lambda item: not item.band):
                donor = None if h.band else h.parent
                amount = h.fraction(point, source)
                if donor in used or not 0 <= amount <= 1:
                    raise ValueError(f"Conflicting or invalid transfer at {obj.name}[{v.index}]")
                used.add(donor)
                if h.band:
                    weights = {k: w*(1-amount) for k, w in weights.items()}
                    weights[h.name] = amount
                elif donor in weights:
                    weights[h.name] = weights[donor]*amount
                    weights[donor] *= 1-amount
            if not any(weights.get(h.name, 0) > .0001 for h in selected):
                continue
            keep = sorted(((w, k) for k, w in weights.items() if w > .0001),
                          reverse=True)[:limit]
            total = sum(w for w, k in keep)
            for w, k in keep:
                if k in counts:
                    counts[k] += 1
            edits.append((obj, v.index, tuple(source), [(k, w/total) for w, k in keep]))
    if not all(counts.values()):
        raise ValueError(f"Unweighted helpers: {counts}")
    active = bpy.context.view_layer.objects.active
    selected = rig.select_get()
    try:
        bpy.context.view_layer.objects.active = rig
        rig.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        for h in helpers:
            b = rig.data.edit_bones.new(h.name)
            b.parent = rig.data.edit_bones[h.parent]
            b.head, b.tail = h.pivot, h.pivot + Vector(tail)
    finally:
        if rig.mode == 'EDIT':
            bpy.ops.object.mode_set(mode="OBJECT")
        rig.select_set(selected)
        bpy.context.view_layer.objects.active = active
    for obj, index, old, new in edits:
        groups = obj.vertex_groups
        for name in old:
            groups[name].remove([index])
        for name, value in new:
            (groups.get(name) or groups.new(name=name)).add([index], value, "REPLACE")
    return counts


def key(rig, name, frame, angles, offset=None):
    """Write rest-relative rotation (rig XYZ degrees) and optional rig translation."""
    b = rig.pose.bones[name]
    rest = b.bone.matrix_local.to_quaternion()
    b.rotation_mode = "QUATERNION"
    b.rotation_quaternion = rest.inverted() @ Euler(tuple(map(radians, angles))).to_quaternion() @ rest
    b.keyframe_insert("rotation_quaternion", frame=frame, group=name)
    if offset is not None:
        b.location = rest.inverted() @ Vector(offset)
        b.keyframe_insert("location", frame=frame, group=name)


def swing(rig, frame, phase, side, *, cuff=None, skirt=None, walk=False,
          lift=0., reach=0., bend=0., sit=0., fall=1.3, delay=.62,
          sleeve_gain=1., hem_gain=1.):
    """Bake one side at one sample. Phase in radians, side +/-1. Z up, -Y front."""
    lag = side*sin(phase-delay)
    if cuff:
        wave = 2.8*lag if walk else 3.2*sin(phase-.48)*(lift+reach)
        key(rig, cuff, frame, (sleeve_gain*(wave+.09*bend), side*.9*lift*sleeve_gain, 0))
    if skirt:
        wave = .85*lag if walk else .55*side*sin(phase-.4)
        key(rig, skirt, frame, (fall*sit+hem_gain*wave, 0, 0))


def compress(rig, name, frame, sit, angle, offset):
    """Key a pelvis band including its return to neutral."""
    key(rig, name, frame, (angle*sit, 0, 0), tuple(x*sit for x in offset))
