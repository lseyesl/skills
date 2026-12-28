"""Blender worker for part_projection. Render opaque geometry at pixel centres."""
import json
import sys
from pathlib import Path

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

# horizontal axis, horizontal sign, depth axis, direction into scene
AXES = {'front': (0, 1, 1, 1), 'back': (0, -1, 1, -1),
        'side': (1, 1, 0, -1), 'left': (1, 1, 0, -1), 'right': (1, -1, 0, 1)}


def geometry(config):
    graph = bpy.context.evaluated_depsgraph_get()
    vertices, triangles = [], []
    groups = [[] for _ in config['parts']]
    names = [set() for _ in groups]
    for obj in bpy.context.scene.objects:
        if (obj.type not in {'MESH', 'CURVE', 'SURFACE', 'FONT'} or obj.hide_render
                or obj.name in config.get('exclude', [])):
            continue
        ev = obj.evaluated_get(graph)
        mesh = ev.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
        try:
            mesh.calc_loop_triangles()
            if not mesh.loop_triangles:
                continue
            offset, start = len(vertices), len(triangles)
            matrix = ev.matrix_world
            vertices.extend(tuple(matrix @ v.co) for v in mesh.vertices)
            triangles.extend(tuple(offset + i for i in tri.vertices) for tri in mesh.loop_triangles)
            for part, group, found in zip(config['parts'], groups, names):
                if obj.name in part.get('objects', []) or obj.name.startswith(tuple(part.get('prefixes', []))):
                    group.extend(range(start, len(triangles)))
                    found.add(obj.name)
                    continue
                slots = {i for i, slot in enumerate(ev.material_slots)
                         if slot.material and slot.material.name in part.get('materials', [])}
                attrs = [(mesh.attributes.get(k), value) for k, value in part.get('attributes', {}).items()]
                attrs = [(attr, value) for attr, value in attrs if attr and attr.domain == 'FACE']
                if slots or attrs:
                    for i, tri in enumerate(mesh.loop_triangles, start):
                        if tri.material_index in slots or any(
                                a.data[tri.polygon_index].value == v for a, v in attrs):
                            group.append(i)
                            found.add(obj.name)
        finally:
            ev.to_mesh_clear()
    return vertices, triangles, groups, names


def project(config, output):
    bpy.context.scene.frame_set(config.get('frame', 1))
    vertices, triangles, groups, names = geometry(config)
    points = np.asarray(vertices)
    size = config.get('resolution', 256)
    if triangles:
        used = points[np.unique(triangles)]
        low, high = used.min(0), used.max(0)
        if high[2] <= low[2]:
            raise ValueError('Zero body height')
        scene = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
    else:
        low, high = np.zeros(3), np.ones(3)
    scale = (high[2] - low[2]) / size
    maps = {'counts': [len(g) for g in groups], 'names': json.dumps([sorted(n) for n in names]),
            'bounds': [low, high]}
    for view in config.get('views', ['front', 'side', 'back']):
        x, sign, depth, step = AXES[view]
        centre = (high[x] + low[x]) / 2
        extent = max((high[x] - low[x]) / (2 * scale), size / 2)
        for part in config['parts']:
            for u, _ in part.get('targets', {}).get(view, []):
                extent = max(extent, abs(u) * size / 100)
        half = int(np.ceil(extent))
        if half > size * 4:
            raise ValueError('Projection too wide. Check geometry and target units')
        origin, direction = [0., 0., 0.], [0., 0., 0.]
        origin[depth] = (low if step > 0 else high)[depth] - step * scale
        direction[depth] = step

        def cast(tree, bounds):
            image = np.full((size, 2 * half), -1, dtype=np.int32)
            if tree is None:
                return image
            a, b = bounds
            left, right = sorted((v - centre) * sign / scale + half for v in (a[x], b[x]))
            for j in range(max(0, int((high[2]-b[2])/scale)-1), min(size, int((high[2]-a[2])/scale)+2)):
                origin[2] = high[2] - (j + .5) * scale
                for i in range(max(0, int(left)-1), min(2*half, int(right)+2)):
                    origin[x] = centre + sign * (i + .5 - half) * scale
                    hit = tree.ray_cast(origin, direction)[2]
                    if hit is not None:
                        image[j, i] = hit
            return image

        hits = cast(scene if triangles else None, (low, high))
        maps[view] = hits >= 0
        for index, group in enumerate(groups):
            visible = np.isin(hits, group)
            isolated = visible
            if group:
                faces = [triangles[i] for i in group]
                pts = points[np.unique(faces)]
                tree = BVHTree.FromPolygons(vertices, faces, all_triangles=True)
                isolated = (cast(tree, (pts.min(0), pts.max(0))) >= 0) | visible
            maps[f'{view}_{index}'] = np.stack([visible, isolated])
    np.savez(output, **maps)


if __name__ == '__main__':
    jobs = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text())
    for config, output in jobs:
        project(config, output)
