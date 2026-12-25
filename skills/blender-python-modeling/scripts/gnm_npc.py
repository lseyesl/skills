"""Bake body and facial identities on a fitted, rigged GNM character.

Rig space is right-handed, +Z up, -Y forward. Coordinates are normalized
against a reference stature. Use a fresh source for each identity.
"""

from dataclasses import dataclass, fields
import numpy as np


def ramp(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


@dataclass(frozen=True)
class Identity:
    height: float = 1.0
    shoulders: float = 1.0
    waist: float = 1.0
    hips: float = 1.0
    depth: float = 1.0
    stoop: float = 0.0
    face: float = 1.0
    length: float = 1.0
    jaw: float = 1.0
    cheeks: float = 1.0
    eye_spacing: float = 1.0
    nose: float = 1.0

    def __post_init__(self):
        bounds = dict(
            height=(0.8, 1.2),
            stoop=(0, 0.12),
            waist=(0.72, 1.5),
            depth=(0.75, 1.5),
            eye_spacing=(0.88, 1.12),
            length=(0.85, 1.16),
        )
        for f in fields(self):
            low, high = bounds.get(f.name, (0.77, 1.3))
            value = getattr(self, f.name)
            if type(value) not in (float, int) or not low <= value <= high:
                raise ValueError(f"{f.name} outside [{low}, {high}]")


def deform(points, identity, *, floor, stature, eye, center=0.0):
    """Map an (...,3) array, including a stack of absolute shape-key positions."""
    p = np.asarray(points, dtype=float)
    if p.shape[-1:] != (3,) or not np.isfinite(p).all():
        raise ValueError("Expected finite XYZ positions")
    if (
        not np.isfinite([floor, stature, eye, center]).all()
        or stature <= 0
        or not 0.7 < (eye - floor) / stature < 1.05
    ):
        raise ValueError("Check reference height and eye level")
    q = identity
    x, y, z = np.moveaxis(p, -1, 0)
    h = (z - floor) / stature
    e = (z - eye) / stature
    u = (x - center) / stature
    head = ramp((e + 0.091) / 0.046)
    # Coherent transverse scaling protects sleeves, hands and common seam vertices.
    waist = ramp((h - 0.51) / 0.115)
    chest = ramp((h - 0.63) / 0.13)
    width = 1 + (q.hips - 1) * ramp(h / 0.4)
    width += (q.waist - width) * waist
    width += (q.shoulders - width) * chest
    front = ramp((-y / stature - 0.018) / 0.032)
    lower = ramp((-e - 0.009) / 0.034) * ramp((e + 0.084) / 0.021)
    cheek = np.exp(-(((e + 0.019) / 0.017) ** 2)) * ramp((abs(u) - 0.009) / 0.023)
    fx = u * ((q.face - 1) + (q.jaw - 1) * lower + (q.cheeks - 1) * cheek * front)
    fx += q_spacing(u, e, front, q.eye_spacing)
    nose = front * np.exp(-((u / 0.011) ** 2) - ((e + 0.019) / 0.013) ** 2)
    fy = -(q.nose - 1) * 0.029 * nose - (q.cheeks - 1) * 0.012 * front * cheek
    # Limit the influence of waist girth on the outboard part of a sleeve.
    # Integrate the scale along X so even a large waist cannot invert it.
    sleeve = (
        np.sign(x) * np.maximum(abs(x) - 0.085 * stature, 0) * ramp((h - 0.42) / 0.09)
    )
    body_x = x * (width - 1) + sleeve * (q.shoulders - width)
    out_x = x + body_x * (1 - head) + stature * fx * head
    trunk = ramp((h - 0.29) / 0.23) * (1 - head)
    out_y = y * (1 + (q.depth - 1) * trunk) + stature * (
        fy - q.stoop * ramp((h - 0.51) / 0.42)
    )
    out_z = z + stature * (
        (q.height - 1) * np.minimum(h / 0.81, 1) + (q.length - 1) * e * head
    )
    return np.stack((out_x, out_y, out_z), axis=-1)


def q_spacing(u, e, front, spacing):
    return (
        (spacing - 1) * 0.018 * np.tanh(u / 0.009) * np.exp(-((e / 0.016) ** 2)) * front
    )


def bake(rig, identity, **frame):
    """Blender adapter for unanimated rest rigs. Bake all bound meshes and rest bones."""
    import bpy
    from mathutils import Vector

    if rig.type != "ARMATURE" or bpy.context.mode != "OBJECT" or rig.data.users != 1:
        raise ValueError("Select a single-user rest armature in Object mode")
    if rig.animation_data and (
        rig.animation_data.action or rig.animation_data.nla_tracks
    ):
        raise ValueError("Detach actions, then retarget after baking the proportions")
    objects = [
        o
        for o in bpy.context.scene.objects
        if o.type == "MESH" and o.find_armature() == rig
    ]
    if not objects or any(o.data.users != 1 for o in objects):
        raise ValueError("Expected bound, single-user meshes")
    mapper = lambda p: deform(p, identity, **frame)
    rest = {b.name: mapper([b.head_local[:], b.tail_local[:]]) for b in rig.data.bones}
    for obj in objects:
        mesh = obj.data
        mat = np.array(rig.matrix_world.inverted() @ obj.matrix_world)
        linear = mat[:3, :3]
        inverse = np.linalg.inv(linear)

        def local(p):
            return (mapper(p @ linear.T + mat[:3, 3]) - mat[:3, 3]) @ inverse.T

        def read(data):
            buf = np.empty((len(data), 3), "f")
            data.foreach_get("co", buf.ravel())
            return buf.astype(float)

        base = read(mesh.vertices)
        # Inverse-transpose transport keeps authored split normals on painted facets.
        if mesh.has_custom_normals:
            n = np.array([v.vector[:] for v in mesh.corner_normals])
            idx = np.array([v.vertex_index for v in mesh.loops])
            eps = frame["stature"] * 1.0e-5
            jac = np.stack(
                [
                    (local(base + d) - local(base - d)) / (2 * eps)
                    for d in np.eye(3) * eps
                ],
                axis=-1,
            )
            if np.any(np.linalg.det(jac) <= 0):
                raise ValueError("Fold in identity field, reduce extreme proportions")
            n = np.einsum("ni,nij->nj", n, np.linalg.inv(jac)[idx])
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1.0e-9)
        if mesh.shape_keys:
            for key in mesh.shape_keys.key_blocks:
                key.data.foreach_set("co", local(read(key.data)).astype("f").ravel())
        mesh.vertices.foreach_set("co", local(base).astype("f").ravel())
        mesh.update()
        if mesh.has_custom_normals:
            mesh.normals_split_custom_set(n.tolist())
            mesh.update()
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for bone in rig.data.edit_bones:
            bone.head, bone.tail = map(Vector, rest[bone.name])
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
