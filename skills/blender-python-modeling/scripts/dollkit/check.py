#!/usr/bin/env python3
"""Checks before handing the model over.
usage: run.sh check.py out_folder [--layers "Cape>Body,Skirt>Petticoat"] [--poses poses.json] [--skip Inner,Lining] [--model lighter_level.glb]
files:  same joints in the same order in every GLB, weights add up to 1, no missing texture, every path of manifest.json exists
layers: in every pose, no point of the outer part lies inside the inner part (poke-through).  Faces whose material name contains a --skip word
        (under-shells, linings) are meant to be hidden and are left out
poses.json: {"arms up": {"LeftUpperArm": [0, 0, 70]}}  (degrees round the bone's own axes)"""
import argparse, glob, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dollkit      # adds the packages
import numpy as np
from dollkit.glb import Glb
from dollkit.io import jload

def files(out):
    bad = []; order = None
    for f in sorted(glob.glob(glob.escape(out) + '/**/*.glb', recursive=True)):
        g = Glb(f); J = g.j; n = os.path.relpath(f, out); j = [J['nodes'][i]['name'] for i in J['skins'][0]['joints']] if J.get('skins') else []; order = order or j; tri = 0
        if not j or j != order: bad.append(f'{n}: joints differ')
        for m in J['meshes']:
            for p in m['primitives']:
                tri += J['accessors'][p['indices']]['count'] // 3; w = g.get(p['attributes']['WEIGHTS_0']) if 'WEIGHTS_0' in p['attributes'] else None
                if w is None or not np.isfinite(w).all() or (w < 0).any() or abs(w.sum(1) - 1).max() > .02: bad.append(f"{n}: weights of {m['name']}")
                if 'NORMAL' not in p['attributes'] or (np.linalg.norm(g.get(p['attributes']['NORMAL']), axis=1) < .5).any(): bad.append(f"{n}: {m['name']} would show black faces, run darkfaces.py")
        for im in J.get('images', []):
            if 'bufferView' not in im and not os.path.exists(os.path.join(os.path.dirname(f), im.get('uri', '?'))): bad.append(f'{n}: missing texture')
        print(f'{n:34s} joints {len(j):4d}  triangles {tri:7d}  textures {len(J.get("images", []))}')
    if not order: bad.append('no GLB with a skeleton found')
    M = jload(out + '/manifest.json')
    def walk(o):
        if isinstance(o, dict): [walk(v) for v in o.values()]
        elif isinstance(o, list): [walk(v) for v in o]
        elif isinstance(o, str) and o.rsplit('.', 1)[-1] in ('glb', 'png', 'fbx', 'blend') and not os.path.exists(f'{out}/{o}'): bad.append('manifest: ' + o)
    walk(M); return bad
def layers(blend, pairs, poses, tol, skip):
    import bpy; from mathutils import Euler; from mathutils.bvhtree import BVHTree
    if blend.lower().endswith('.glb'): bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=os.path.abspath(blend))
    else: bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend), use_scripts=False)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); bad = []; names = {n for p in pairs for n in p}
    if not math.isfinite(tol) or tol <= 0:
        raise ValueError('Expected a positive finite ray distance')
    arm.animation_data_clear()
    for n in names:
        if n not in bpy.data.objects: raise SystemExit(f'no object {n}; there are: ' + ', '.join(o.name for o in bpy.data.objects if o.type == 'MESH'))
        o = bpy.data.objects[n]; o.hide_viewport = False; o.hide_set(False)
        for m in o.modifiers:
            if m.type == 'SOLIDIFY': m.show_viewport = False
    for pn, pose in poses.items():
        unknown = set(pose) - set(arm.pose.bones.keys())
        if unknown:
            raise ValueError(f'{pn}: unknown bones {sorted(unknown)}')
        for b in arm.pose.bones: b.rotation_mode = 'XYZ'; b.rotation_euler = Euler([math.radians(v) for v in pose.get(b.name, (0, 0, 0))])
        bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); E = {}
        for n in names: e = bpy.data.objects[n].evaluated_get(dg); m = e.to_mesh(); ok = [not any(w and w in (s.name if s else '') for w in skip) for s in m.materials] or [True]; use = sorted({i for p in m.polygons if ok[min(p.material_index, len(ok) - 1)] for i in p.vertices}); E[n] = ([m.vertices[i].co.copy() for i in use], [m.vertices[i].normal.copy() for i in use], BVHTree.FromPolygons([v.co for v in m.vertices], [list(p.vertices) for p in m.polygons])); e.to_mesh_clear()
        for outer, inner in pairs:
            V, N, _ = E[outer]; T = E[inner][2]; hit = 0; deep = 0.
            if not V or outer == inner:
                raise ValueError('Expected distinct layers and nonempty outer samples')
            for v, n in zip(V, N):
                p, q, _, d = T.ray_cast(v + n * 1e-5, n, tol)
                if p is not None and q.dot(n) > .2: hit += 1; deep = max(deep, d)
            print(f'{pn:14s} {outer} over {inner}: {hit} of {len(V)} points inside' + (f', up to {deep * 1000:.1f} mm' if hit else ''))
            if hit > len(V) * .002: bad.append(f'{pn}: {inner} pokes through {outer}')
    return bad
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('out'); p.add_argument('--layers', default=''); p.add_argument('--poses'); p.add_argument('--model', help='check the layers of this .blend or .glb instead, for example a lighter level'); p.add_argument('--tol', type=float, default=.02); p.add_argument('--skip', default='Inner,Lining'); a = p.parse_args(); bad = files(a.out)
    if a.layers: M = jload(a.out + '/manifest.json'); poses = {'rest': {}, **(jload(a.poses) if a.poses else {})}; bad += layers(a.model or f"{a.out}/{M['files']['editable']}", [tuple(x.strip().split('>')) for x in a.layers.split(',')], poses, a.tol, a.skip.split(','))
    print('\n'.join(['problems:'] + bad) if bad else 'static package precheck passed for selected inputs only'); sys.exit(bool(bad))
if __name__ == '__main__': main()
