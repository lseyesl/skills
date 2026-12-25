"""Evaluated wardrobe geometry. A 20 mm outward ray misses deeply buried cloth."""
from math import isfinite
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import bmesh

from contact_track import number


def surface(obj, graph, unit, closed=False):
    obj = obj.evaluated_get(graph)
    if obj.type != 'MESH':
        raise ValueError('Layer needs a mesh: ' + obj.name)
    mesh = obj.to_mesh()
    try:
        points = [(obj.matrix_world @ v.co) * unit for v in mesh.vertices]
        faces = [list(p.vertices) for p in mesh.polygons]
        if (not faces or not all(isfinite(x) for p in points for x in p)
                or not obj.matrix_world.to_3x3().determinant()):
            raise ValueError('Invalid evaluated geometry: ' + obj.name)
        if closed:
            bm = bmesh.new()
            try:
                bm.from_mesh(mesh)
                if not all(e.is_manifold and e.is_contiguous for e in bm.edges):
                    raise ValueError('Containment needs a consistently oriented closed inner mesh')
            finally:
                bm.free()
        return points, BVHTree.FromPolygons(points, faces)
    finally:
        obj.to_mesh_clear()


def inside(tree, point, epsilon):
    # Count crossings all the way out, independent of normal direction. Retry
    # near grazing hits rather than guessing from one nearest face.
    votes = []
    for ray in ((1,.312,.127), (-.193,1,.487), (.341,-.619,1)):
        direction = Vector(ray).normalized()
        origin = point
        for count in range(256):
            hit, normal, _, _ = tree.ray_cast(origin, direction)
            if hit is None:
                votes.append(count % 2)
                break
            if abs(normal.dot(direction)) < 1e-5:
                break
            following = hit + direction * epsilon
            if (following - origin).dot(direction) <= 0:
                break
            origin = following
        if len(votes) == 2 and votes[0] == votes[1]:
            return bool(votes[0])
    if len(votes) < 2 or (len(votes) == 2 and votes[0] != votes[1]):
        raise ValueError('Ambiguous containment, inspect scale and topology')
    return sum(votes) >= 2


def check_layers(scene, spec, frames, evaluate):
    """Report every sampled frame, including contacts below the old point-ratio gate."""
    outer, inner = (scene.objects[spec[k]] for k in ('outer', 'inner'))
    mode = spec['mode']
    if outer == inner or mode not in ('closed', 'intersection'):
        raise ValueError('Expected distinct outer / inner and an explicit layer mode')
    unit = scene.unit_settings.scale_length
    tol = number(spec.get('penetration_m', 0), 'penetration_m', minimum=0)
    if mode == 'intersection' and tol:
        raise ValueError('No depth tolerance for intersection-only checks')
    rows = []
    for frame in frames:
        graph = evaluate(frame)
        points, cloth = surface(outer, graph, unit)
        _, volume = surface(inner, graph, unit, mode == 'closed')
        pairs = cloth.overlap(volume)
        row = dict(frame=frame, intersections=len(pairs), example_faces=pairs[:5])
        if mode == 'closed':
            buried = []
            for i, p in enumerate(points):
                distance = volume.find_nearest(p)[3]
                if distance > max(tol, 1e-7) and inside(volume, p, 1e-7):
                    buried.append((distance, i))
            row.update(vertices=len(points), buried=len(buried),
                       worst_m=max(buried, default=(0, None))[0],
                       example_vertices=[i for _, i in sorted(buried, reverse=True)[:5]])
        row['failed'] = bool(pairs or row.get('buried'))
        rows.append(row)
    return dict(status='REVISE' if any(r['failed'] for r in rows) else 'PASS',
                mode=mode, measures=rows)
