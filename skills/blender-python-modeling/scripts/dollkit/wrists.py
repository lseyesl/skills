#!/usr/bin/env python3
"""Measures how flat the wrists get wrung while the character moves, and repairs it in the motion data.
usage: run.sh wrists.py model.glb [--fps 30]                       only measure
       run.sh wrists.py model.glb --fix out.glb         give the forearm a share of the twist, then measure again
       [--share 0.5] [--hands LeftHand,RightHand] [--limit 0.6]
Why: a hand that turns while the forearm stays puts the whole twist into one narrow band of the mesh, which shrinks like a wrung towel (at 90 degrees about 70 % of
the thickness is left, at 180 nothing).  The repair turns the forearm along by --share of that angle and turns everything below it back, so hand, fingers and props stay exactly where they were."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dollkit
import numpy as np
from scipy.spatial import ConvexHull, QhullError
from dollkit.glb import Glb, qaxis, qinv, qmul, qrot

FPS = 30
def section(P):
    """area of a ring of points, seen along the direction in which the ring is flattest"""
    P = P - P.mean(0); Q = P @ np.linalg.svd(P, full_matrices=False)[2][:2].T
    try: return ConvexHull(Q).volume
    except (QhullError, ValueError): return 0.
def arms(g, hands):
    out = []
    for h in hands:
        i = next((i for i, n in enumerate(g.names) if n.split(':')[-1] == h), None)
        if i is not None and i in g.parent: out.append((h, g.parent[i], i))
    return out or sys.exit('no hand bones found: name them with --hands')
def measure(g, A):
    """{motion: {hand: share of the wrist's cross-section left, per frame}}"""
    skin = g.j['skins'][0]; joints = skin['joints']; ib = g.get(skin['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float); V, I, W, own = [], [], [], []
    for q, _, p in g.primitives():
        a = p['attributes']
        if 'skin' in q and 'JOINTS_0' in a: V.append(g.get(a['POSITION']).astype(float)); I.append(g.get(a['JOINTS_0'], raw=True).astype(int)); W.append(g.get(a['WEIGHTS_0']).astype(float)); own.append(np.full(len(V[-1]), len(own)))
    V, I, W = map(np.vstack, (V, I, W)); own = np.concatenate(own); W /= W.sum(1, keepdims=True); at = {j: np.linalg.inv(ib[k])[:3, 3] for k, j in enumerate(joints)}; num = {j: k for k, j in enumerate(joints)}; rings = []
    for name, fore, hand in A:
        if fore not in at or hand not in at: continue
        d = at[hand] - at[fore]; long = np.linalg.norm(d); d = d / long; u = (V - at[fore]) @ d; off = np.linalg.norm(np.cross(V - at[fore], d), axis=1); mine = np.where(np.isin(I, [num[fore], num[hand]]), W, 0).sum(1) > .6
        for c, part in ((c, k) for c in np.arange(.80, 1.07, .03) for k in np.unique(own)):                        # sleeve, arm and glove one by one: a stiff one would hide a wrung one
            m = np.where((np.abs(u / long - c) < .035) & mine & (off < long * .5) & (own == part))[0]
            if len(m) > 8 and section(V[m]) > 0: rings.append((name, m, section(V[m])))
    if not rings: sys.exit('no mesh found round the wrists')
    out = {}
    for a in g.anims:
        n = a.get('name', '?'); t = np.arange(0, g.seconds(a) + 1e-6, 1 / FPS); M = g.world(g.track(a, t)); out[n] = {}
        for name, m, rest in rings:
            H = np.c_[V[m], np.ones(len(m))]; X = np.zeros((len(t), len(m), 3))
            for k in np.unique(I[m]): w = np.where(I[m] == k, W[m], 0).sum(1); X += w[None, :, None] * np.einsum('tij,nj->tni', (M[joints[k]] @ ib[k])[:, :3], H) if w.any() else 0
            left = np.array([section(x) / rest for x in X]); out[n][name] = np.minimum(out[n].get(name, 9), left)
    return out
def report(R, limit):
    worst = 9
    for n, q in R.items():
        for h, v in q.items(): worst = min(worst, v.min()); print(f'  {n:12s} {h:12s} thinnest {v.min():.2f} at {v.argmin() * 1 / FPS:.2f} s, below {limit:g} for {np.mean(v < limit) * 100:.0f} % of the time' + ('   <- wrung' if v.min() < limit else ''))
    return worst
def repair(g, A, share):
    """returns the largest movement of any other bone, in % of the forearm (should be 0)"""
    moved = 0.
    for a in g.anims:
        F = round(g.seconds(a) * FPS); t = np.arange(F + 1) / FPS; L = g.track(a, t); before = g.world(L); new = {}
        for name, fore, hand in A:
            ax = g.rest[hand][0] / np.linalg.norm(g.rest[hand][0]); D = qmul(L[hand][1], qinv(np.repeat(g.rest[hand][1][None], len(t), 0))); s = D[:, :3] @ ax; th = 2 * np.arctan2(s, D[:, 3]); sure = np.hypot(s, D[:, 3]) > .2       # a hand bent right back has no clear twist angle
            if not sure.any(): continue
            th = np.interp(t, t[sure], np.unwrap(th[sure])); th -= 2 * np.pi * np.round(np.median(th) / (2 * np.pi)); closed = np.abs((L[hand][1][0] * L[hand][1][-1]).sum()) > .99999
            if np.abs(th).max() < np.radians(4): continue
            if closed and abs(th[0] - th[-1]) > 1: print(f"  {a.get('name')}: {name} makes a full turn in this loop, left as it is"); continue
            q = qaxis(ax, th * share); L[fore][1] = qmul(L[fore][1], q); new[fore, 'rotation'] = L[fore][1]
            for c in g.nodes[fore].get('children', []):                                             # what hangs on the forearm turns back
                L[c][1] = qmul(qinv(q), L[c][1]); L[c][0] = qrot(qinv(q), L[c][0]); new[c, 'rotation'] = L[c][1]
                if np.abs(L[c][0] - g.rest[c][0]).max() > 1e-6 * np.linalg.norm(g.rest[hand][0]): new[c, 'translation'] = L[c][0]
        if not new: continue
        after = g.world(L); fores = {f for _, f, _ in A}; long = np.linalg.norm(g.rest[A[0][2]][0]); moved = max([moved] + [np.abs(before[i][:, :3, 3] - after[i][:, :3, 3]).max() / long * 100 for i in range(len(g.nodes)) if i not in fores])
        g.retrack(a, t, new)
    return moved
if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('file'); p.add_argument('--fix', metavar='OUT'); p.add_argument('--share', type=float, default=.5); p.add_argument('--hands', default='LeftHand,RightHand'); p.add_argument('--limit', type=float, default=.6)
    p.add_argument('--fps', type=float, default=30., help='sample rate of the exported action')
    a = p.parse_args()
    if not np.isfinite(a.fps) or not 0 < a.fps <= 1000:
        p.error('Expected fps in (0, 1000]')
    FPS = a.fps
    g = Glb(a.file); A = arms(g, a.hands.split(','))
    if a.fix and os.path.lexists(a.fix):
        p.error('Choose a new output path for --fix')
    if not g.anims: sys.exit('no motion in this file')
    w = report(measure(g, A), a.limit)
    if a.fix:
        m = repair(g, A, a.share); assert m < .1, f'another bone moved by {m:.2f} %'; g.save(a.fix); print(f'repaired -> {a.fix} (other bones moved at most {m:.4f} % of a forearm)'); w = report(measure(Glb(a.fix), A), a.limit)
    sys.exit(bool(w < a.limit))
