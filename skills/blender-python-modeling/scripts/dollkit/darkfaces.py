#!/usr/bin/env python3
"""Finds, and repairs, faces that turn black in an engine because their normals are broken.
usage: run.sh darkfaces.py model.glb [more.glb ...]          only look
       run.sh darkfaces.py --fix model.glb [more.glb ...]    repair in place
Cause: reducing the triangle count squeezes thin things (belts, cuffs, handles) until front and back share a point.  Their normals cancel out to zero and
the face renders black.  Viewers that work out normals themselves do not show it.  The repair gives front and back a point each; shape, uv, bones and motion stay as they are."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dollkit
import numpy as np
from dollkit.glb import SCALE, Glb

def repair(V, N, T):
    """returns (which old point every new point copies, new normals, new triangles); only triangles that touch a broken normal change"""
    N = N.copy(); T = T.copy(); f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); area = np.linalg.norm(f, axis=1); u = f / np.maximum(area, 1e-20)[:, None]
    bad = ~(np.linalg.norm(N, axis=1) > .5); size = np.ptp(V, axis=0).max() or 1.; place = np.unique(np.round(V / (size * 1e-5)).astype(np.int64), axis=0, return_inverse=True)[1].ravel(); near = {}; want = set(place[bad].tolist())
    for t, corner in enumerate(place[T].tolist()):
        for k in set(corner) & want: near.setdefault(k, []).append(t)
    source = list(range(len(V))); normal = N.tolist(); made = {}; taken = set()
    for t, c in zip(*np.where(bad[T])):
        v = int(T[t, c]); around = np.array(near[int(place[v])]); same = u[around] @ u[t] > .3                           # neighbours on the same side only
        n = f[around[same]].sum(0) if same.any() else f[around[area[around].argmax()]]; l = np.linalg.norm(n); n = n / l if l > 1e-20 else np.array([0, 0, 1.]); key = (v, *np.round(n, 3).tolist())
        if key not in made:
            if v in taken: source.append(v); normal.append(n.tolist()); made[key] = len(source) - 1
            else: taken.add(v); made[key] = v; normal[v] = n.tolist()
        T[t, c] = made[key]
    normal = np.array(normal); normal[~(np.linalg.norm(normal, axis=1) > .5)] = (0, 0, 1); return np.array(source), normal, T

def look(path, fix=False):
    """number of broken points; repaired when fix"""
    g = Glb(path); points = faces = 0; seen = set()
    for _, name, p in g.primitives():
        A = p['attributes']; key = tuple(sorted(A.items()))
        if key in seen or p.get('mode', 4) != 4 or 'indices' not in p: continue
        seen.add(key)
        if 'NORMAL' not in A: print(f'{os.path.basename(path)}: {name} has no normals at all; export them'); points += 1; continue
        V, N, T = g.get(A['POSITION']).astype(float), g.get(A['NORMAL']).astype(float), g.get(p['indices']).reshape(-1, 3).astype(np.int64); bad = ~(np.linalg.norm(N, axis=1) > .5); used = np.zeros(len(V), bool); used[T] = True; bad &= used
        if not bad.any(): continue
        points += int(bad.sum()); faces += int(bad[T].any(1).sum()); print(f'{os.path.basename(path)}: {name}: {bad.sum()} broken points, {bad[T].any(1).sum()} faces')
        if fix:
            if 'targets' in p: raise SystemExit(f'{name} has shape keys: repair it before they are made')
            source, normal, T = repair(V, np.where(bad[:, None], 0, N), T)
            for k, i in list(A.items()):
                a = g.j['accessors'][i]; x = g.get(i, raw=True)[source].copy(); old = bad[source]
                if k == 'NORMAL': m = SCALE.get(x.dtype.type, 1.) if a.get('normalized') else 1.; x[old] = np.round(normal[old] * m).astype(x.dtype) if m > 1 else normal[old]
                more = {q: a[q] for q in ('normalized',) if q in a}
                if k == 'POSITION': more.update(min=x.min(0).tolist(), max=x.max(0).tolist())
                A[k] = g.put(x, a['type'], **more)
            p['indices'] = g.put(T.reshape(-1, 1).astype(np.uint16 if len(source) < 65536 else np.uint32), 'SCALAR')
    if fix and points: g.save(path)
    print(f'{os.path.basename(path)}: ' + ('fine' if not points else f'{points} points, {faces} faces ' + ('repaired' if fix else 'would be black (run again with --fix)'))); return points

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('files', nargs='+'); p.add_argument('--fix', action='store_true'); a = p.parse_args(); n = sum(look(f, a.fix) for f in a.files); sys.exit(bool(n and not a.fix))
