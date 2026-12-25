"""Inspect generated meshes and seed sleeve weights on a fresh Blender costume."""
from math import floor, isfinite


def islands(mesh):
    """Edge-connected rest polygons. No joining across UV splits or deletion."""
    count = len(mesh.polygons)
    if not count:
        raise ValueError("Expected a mesh with faces")
    parent = list(range(count))

    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    edges = {}
    for face in mesh.polygons:
        for edge in face.edge_keys:
            first = edges.setdefault(edge, face.index)
            parent[root(face.index)] = root(first)
    groups = {}
    for i in range(count):
        groups.setdefault(root(i), []).append(i)
    parts = sorted(groups.values(), key=len, reverse=True)
    return {"faces": count, "components": len(parts), "largest_fraction": len(parts[0]) / count,
            "face_ids": parts}


def sleeve_copy(source, rig, *, torso, sides, protected, blend):
    """Seed a separate test mesh from painted sleeve masks and rest bone axes.

    sides maps each mask name to (upper arm, forearm, wrist). Protected vertices
    stay on torso. Outside the sleeves this is a rigid diagnostic fit only.
    """
    if (source.type != "MESH" or source.mode != "OBJECT" or not source.data.vertices
            or source.parent or source.constraints or source.animation_data
            or any(m.type == "ARMATURE" for m in source.modifiers)):
        raise ValueError("Use an unparented, unbound rest mesh in object mode")
    if rig.type != "ARMATURE" or len(sides) != 2 or not isfinite(blend) or blend <= 0:
        raise ValueError("Expected an armature, two sleeves and a positive blend distance")
    bones = rig.data.bones
    masks = set(sides) | {protected}
    if len(masks) != 3 or not masks.issubset(source.vertex_groups.keys()):
        raise ValueError("Provide two distinct sleeve masks and a protected group")
    if any(b.use_deform and b.name in source.vertex_groups for b in bones):
        raise ValueError("Existing skin weights require a separate transfer workflow")
    axes = {}
    targets = {torso}
    for mask, (upper, lower, wrist) in sides.items():
        if any(name not in bones for name in (upper, lower, wrist)):
            raise ValueError("Unknown arm landmark")
        elbow = bones[lower].head_local
        axis = bones[wrist].head_local - elbow
        if not axis.length_squared or blend > axis.length:
            raise ValueError("Check elbow, wrist and blend units")
        axes[mask] = upper, lower, elbow, axis.normalized()
        targets.update((upper, lower))
    if len(targets) != 5 or any(n not in bones or not bones[n].use_deform for n in targets):
        raise ValueError("Use five distinct deform bones, not control bones")

    to_rig = rig.matrix_world.inverted() @ source.matrix_world
    indices = {source.vertex_groups[n].index: n for n in masks}
    seen = set()
    rows = []
    for v in source.data.vertices:
        weights = {indices[g.group]: g.weight for g in v.groups
                   if g.group in indices and g.weight > 0}
        if protected in weights:
            seen.add(protected)
            weights.clear()
        if len(weights) > 1:
            raise ValueError(f"Both sleeves selected at vertex {v.index}")
        if not weights:
            rows.append({torso: 1.})
            continue
        mask, amount = weights.popitem()
        seen.add(mask)
        upper, lower, elbow, axis = axes[mask]
        distance = (to_rig @ v.co - elbow).dot(axis)
        t = min(1., max(0., .5 + distance / (2 * blend)))
        t = t*t*(3 - 2*t)
        rows.append({torso: 1-amount, upper: amount*(1-t), lower: amount*t})
    if seen != masks:
        raise ValueError("Empty protected region or no usable vertices for a sleeve")
    result = source.copy()
    result.data = source.data.copy()
    groups = {name: result.vertex_groups.new(name=name) for name in sorted(targets)}
    for index, row in enumerate(rows):
        for name, weight in row.items():
            if weight > 0:
                groups[name].add([index], weight, "REPLACE")
    result.modifiers.new("GNM sleeve trial", "ARMATURE").object = rig
    return result


def contact_counts(frames, garment, targets):
    """Count intersecting evaluated garment polygons per target, even with masks.

    Counts have no persistent face identity. No inference about visible penetration.
    """
    import bpy
    from mathutils.bvhtree import BVHTree

    def tree(obj, depsgraph):
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.data
        if not mesh.polygons:
            raise ValueError(f"No evaluated faces on {obj.name}")
        # Use Blender's evaluated tessellation, including its choice of quad diagonal.
        # Retain the mapping only for this frame, since a mask can change topology.
        mesh.calc_loop_triangles()
        faces = [tuple(t.vertices) for t in mesh.loop_triangles]
        owners = [t.polygon_index for t in mesh.loop_triangles]
        points = [evaluated.matrix_world @ v.co for v in mesh.vertices]
        return BVHTree.FromPolygons(points, faces, all_triangles=True), owners

    frames, targets = tuple(frames), tuple(targets)
    if (not frames or not targets or len(set(targets)) != len(targets) or garment in targets
            or any(o.type != "MESH" for o in (garment, *targets))):
        raise ValueError("Supply frames and distinct mesh objects")
    scene = bpy.context.scene
    original = scene.frame_current, scene.frame_subframe
    rows = []
    try:
        for frame in frames:
            scene.frame_set(floor(frame), subframe=frame-floor(frame))
            dg = bpy.context.evaluated_depsgraph_get()
            cloth, owners = tree(garment, dg)
            hits = {o.name: len({owners[i] for i, _ in cloth.overlap(tree(o, dg)[0])})
                    for o in targets}
            rows.append({"frame": frame, "garment_faces": hits})
    finally:
        scene.frame_set(original[0], subframe=original[1])
    return rows
