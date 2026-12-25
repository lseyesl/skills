"""Pose snapshots for Blender wardrobe checks. All distances use world units."""
from math import floor

import bpy
from mathutils.bvhtree import BVHTree


class Surface:
    """Copy evaluated points, retaining rest polygon IDs for stable-topology meshes."""

    def __init__(self, obj, faces=None, *, rest=False):
        source = obj if rest else obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = source.data
        ids = tuple(range(len(mesh.polygons))) if faces is None else tuple(dict.fromkeys(faces))
        if (not ids or min(ids) < 0 or max(ids) >= len(mesh.polygons)
                or len(mesh.vertices) != len(obj.data.vertices)
                or len(mesh.polygons) != len(obj.data.polygons)):
            raise ValueError(f"Invalid region or changed topology on {obj.name}")
        self.ids = ids
        self.points = [source.matrix_world @ v.co for v in mesh.vertices]
        self.faces = [tuple(mesh.polygons[i].vertices) for i in ids]
        if not rest and any(tuple(obj.data.polygons[i].vertices) != face
                            for i, face in zip(ids, self.faces)):
            raise ValueError(f"Changed polygon order on {obj.name}")
        self.tree = BVHTree.FromPolygons(self.points, self.faces)

    def overlaps(self, other=None):
        """Return polygon ID pairs. Self checks exclude neighbors sharing vertices."""
        other = self if other is None else other
        return {(self.ids[i], other.ids[j]) for i, j in self.tree.overlap(other.tree)
                if other is not self or (i < j and set(self.faces[i]).isdisjoint(self.faces[j]))}

    def distances(self, target, vertices):
        """Unsigned nearest distances. Check overlap separately."""
        ids = tuple(vertices)
        if not ids or min(ids) < 0 or max(ids) >= len(self.points):
            raise ValueError("Invalid probe vertices")
        return [target.tree.find_nearest(self.points[i])[3] for i in ids]


def sample(frames, regions, pairs):
    """Sample current action. regions maps labels to (object, rest face IDs or None).

    Set a pair's two labels equal for self tests. Return hits per frame and pair.
    """
    frames, pairs = tuple(frames), tuple(pairs)
    if not frames or not pairs:
        raise ValueError("Need frames and surface pairs")
    regions = {k: (obj, None if ids is None else tuple(ids))
               for k, (obj, ids) in regions.items()}
    scene = bpy.context.scene
    original = scene.frame_current, scene.frame_subframe
    result = {}
    try:
        for frame in frames:
            scene.frame_set(floor(frame), subframe=frame-floor(frame))
            surfaces = {k: Surface(*args) for k, args in regions.items()}
            result[frame] = {(a, b): surfaces[a].overlaps(surfaces[b]) for a, b in pairs}
    finally:
        scene.frame_set(original[0], subframe=original[1])
    return result
