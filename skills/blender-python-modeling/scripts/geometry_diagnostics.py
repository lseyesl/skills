"""Inspect evaluated triangle contacts in a fresh Blender background process.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  -P geometry_diagnostics.py -- --input model.blend --output report.json \
  --frames 1 12 --baseline native.blend --baseline-frame 1 --view front
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import intersect_ray_tri


VIEWS = dict(front=(0, 1, 0), back=(0, -1, 0), right=(-1, 0, 0),
             left=(1, 0, 0), top=(0, 0, -1), bottom=(0, 0, 1))
CATEGORIES = ('same_component', 'between_components', 'between_objects')


def components(size, triangles):
    """Face islands connected through vertices. Ignore loose edges and points."""
    parent = list(range(size))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b, c in triangles:
        roots = root(a), root(b), root(c)
        parent[roots[0]] = parent[roots[1]] = parent[roots[2]] = min(roots)
    return [root(t[0]) for t in triangles]


def append_mesh(obj, graph, points, triangles, labels):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        if not mesh.loop_triangles:
            return None
        offset = len(points)
        matrix = evaluated.matrix_world
        points.extend(matrix @ v.co for v in mesh.vertices)
        faces = [tuple(t.vertices) for t in mesh.loop_triangles]
        ids = components(len(mesh.vertices), faces)
        occurrences = {}
        for face, component in zip(faces, ids):
            triangles.append(tuple(i + offset for i in face))
            # Duplicate indexed faces still contribute distinct triangle pairs.
            vertices = tuple(sorted(face))
            ordinal = occurrences.get(vertices, 0)
            labels.append((obj.name_full, component, vertices, ordinal))
            occurrences[vertices] = ordinal + 1
        # Ignore polygon ordering, preserve indexed loops including multiplicity.
        loops = sorted(tuple(p.vertices) for p in mesh.polygons)
        digest = hashlib.sha256(str((len(mesh.vertices), loops)).encode()).hexdigest()
        return dict(indexed_faces_sha256=digest, triangles=len(faces),
                    components=len(set(ids)))
    finally:
        evaluated.to_mesh_clear()


def locate(a, b):
    """Estimate a point on the intersection using edge crossings in both directions."""
    hits = []
    for source, target in ((a, b), (b, a)):
        for i, start in enumerate(source):
            edge = source[i - 1] - start
            if edge.length_squared:
                hit = intersect_ray_tri(*target, edge, start)
                if hit is not None and (hit - start).length <= edge.length * 1.000001:
                    hits.append(hit)
    return sum(hits, Vector()) / len(hits) if hits else None


def probe(tree, points, first, second, direction, depth, epsilon):
    a, b = ([points[i] for i in face] for face in (first, second))
    point = locate(a, b)
    if point is None:
        return 'unknown', tuple(sum(a + b, Vector()) / 6), 'pair_centroid'
    origin = point - direction * (point.dot(direction) - depth)
    hit = tree.ray_cast(origin, direction)[0]
    status = 'unknown'
    if hit is not None:
        gap = (point - hit).dot(direction)
        if abs(gap) <= epsilon:
            status = 'visible_candidate'
        elif gap > epsilon:
            status = 'occluded_sample'
    return status, tuple(point), 'intersection_sample'


def scan(frame, view):
    bpy.context.scene.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    objects = {}
    points, triangles, labels = [], [], []
    for obj in sorted(bpy.context.view_layer.objects, key=lambda o: o.name_full):
        if obj.type not in {'MESH', 'CURVE', 'SURFACE', 'FONT'} or obj.hide_render:
            continue
        if not obj.visible_get():
            continue
        info = append_mesh(obj, graph, points, triangles, labels)
        if info:
            objects[obj.name_full] = info
    if not triangles or any(not math.isfinite(x) for p in points for x in p):
        raise ValueError('No triangles or non-finite geometry in frame %s' % frame)
    direction = Vector(VIEWS[view])
    depth = min(p.dot(direction) for p in points)
    span = max(p.dot(direction) for p in points) - depth
    epsilon = max(1e-7, span * 1e-6)
    tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    pairs = {}
    for i, j in tree.overlap(tree):
        if i >= j or not set(triangles[i]).isdisjoint(triangles[j]):
            continue
        key = tuple(sorted((labels[i], labels[j])))
        pairs[key] = probe(tree, points, triangles[i], triangles[j],
                           direction, depth - 100 * epsilon, epsilon)
    return dict(frame=frame, objects=objects, depth_epsilon=epsilon, pairs=pairs)


def summarize(current, baseline, limit):
    result = {k: v for k, v in current.items() if k != 'pairs'}
    counts = dict.fromkeys(CATEGORIES, 0)
    changes, groups = {}, {}
    old = baseline['pairs'] if baseline else {}
    now = current['pairs']
    comparable = set()
    if baseline:
        before, after = baseline['objects'], current['objects']
        matches = {}
        for name in sorted(before.keys() | after.keys()):
            if name not in before:
                status = 'missing_baseline'
            elif name not in after:
                status = 'missing_current'
            elif before[name]['indexed_faces_sha256'] != after[name]['indexed_faces_sha256']:
                status = 'topology_mismatch'
            else:
                status = 'matched'
                comparable.add(name)
            matches[name] = status
        result['comparison'] = matches
    for pair in sorted(old.keys() | now.keys()):
        a, b = pair
        category = (CATEGORIES[2] if a[0] != b[0] else
                    CATEGORIES[1] if a[1] != b[1] else CATEGORIES[0])
        if pair in now:
            counts[category] += 1
        if not baseline:
            change = 'current'
        elif a[0] not in comparable or b[0] not in comparable:
            change = 'uncompared_current' if pair in now else 'uncompared_baseline'
        elif pair in now:
            change = 'persistent' if pair in old else 'new'
        else:
            change = 'disappeared'
        changes[change] = changes.get(change, 0) + 1
        visibility, point, method = now[pair] if pair in now else old[pair]
        key = (category, a[:2], b[:2], change, visibility)
        if key not in groups:
            groups[key] = dict(category=category, objects=[a[0], b[0]],
                               components=[a[1], b[1]], change=change, visibility=visibility,
                               source='current' if pair in now else 'baseline',
                               count=0, examples=[])
        group = groups[key]
        group['count'] += 1
        if len(group['examples']) < limit:
            group['examples'].append(dict(triangles=[a[2], b[2]], world_xyz=point,
                                          duplicate_ordinals=[a[3], b[3]], location_method=method))
    return dict(result, counts=counts, changes=changes, groups=list(groups.values()))


def load(path):
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve(strict=True)), load_ui=False,
                             use_scripts=False)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--frames', nargs='+', type=int, default=[1])
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--baseline-frame', type=int, default=1)
    parser.add_argument('--view', choices=VIEWS, default='front')
    parser.add_argument('--examples', type=int, default=3)
    args = parser.parse_args(argv)
    if args.examples < 1 or args.output.suffix.lower() != '.json':
        parser.error('Use positive --examples and a .json output')
    report = dict(input=args.input.name, blender=bpy.app.version_string,
                  view=args.view, ray_direction=VIEWS[args.view], frames=[],
                  scope=[
                      'Active view layer, viewport-visible mesh/curve/surface/font with hide_render false. No separate instances.',
                      'BVH triangle pairs excluding shared vertices. Component ID = minimum vertex index of a face island.',
                      'One opaque orthographic sample per resolvable pair. Occlusion applies only at that point.',
                      'Baseline keys use object name, indexed polygon topology and triangle vertex IDs. Retessellation can change pairs.',
                      'Candidates for review only. No defect, depth, containment or render verdict.'])
    baseline = None
    if args.baseline:
        load(args.baseline)
        baseline = scan(args.baseline_frame, args.view)
        report['baseline'] = dict(summarize(baseline, None, args.examples),
                                  input=args.baseline.name)
    load(args.input)
    for frame in args.frames:
        result = summarize(scan(frame, args.view), baseline, args.examples)
        report['frames'].append(result)
        print('Frame', frame, result['counts'], result['changes'])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)


if __name__ == '__main__':
    main(sys.argv[sys.argv.index('--') + 1:])
