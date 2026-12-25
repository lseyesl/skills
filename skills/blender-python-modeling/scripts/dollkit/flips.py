#!/usr/bin/env python3
"""Finds arms and legs that turn over within one frame while the hand moves calmly, and smooths them out.
usage: run.sh flips.py model.glb [--fps 30]                    only look
       run.sh flips.py model.glb --fix out.glb      repair, then look again
       [--limit 18] [--ends LeftHand,RightHand,LeftFoot,RightFoot]
What is measured: how far a bone rolls round its own length from one frame to the next, not counting what is needed to point where it points.  Up to --limit degrees
is fine, more only while the hand itself turns quickly.  Usual cause: the hand's twist was shared out to the forearm as an angle between -180 and +180; when it passes 180 it
jumps to -180 and the forearm turns right over.  Stills do not show it, sleeves and cuffs flash for one frame.
The repair keeps the first and last frame, hand, fingers, props and feet exactly as they are and spreads the turn over the frames around it, choosing the way that wrings wrist and
elbow least.  Order: wrists.py first, this one last, then measure the wrists once more: a hand that turns further than a real arm can (about 180 degrees) has no good solution, change the motion.  An elbow or knee that jumps itself is only reported: change its direction in the motion"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dollkit
import numpy as np
from dollkit.glb import Glb, quat

FPS = 30; GRID = np.arange(-240, 240.1, 3.)
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9); tr = lambda M: np.swapaxes(M, -1, -2); wrap = lambda a: (a + 180) % 360 - 180
def cross(v): z = 0 * v[..., 0]; return np.stack([np.stack([z, -v[..., 2], v[..., 1]], -1), np.stack([v[..., 2], z, -v[..., 0]], -1), np.stack([-v[..., 1], v[..., 0], z], -1)], -2)
def swing(a, b): c = (a * b).sum(-1); K = cross(np.cross(a, b)); return np.eye(3) + K + K @ K / np.maximum(1 + c, 1e-3)[..., None, None]       # shortest turn from a to b
def spin(axis, deg): t = np.radians(deg)[..., None, None]; K = cross(axis); return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * (K @ K)
def twist(R, axis): s = np.stack([R[..., 2, 1] - R[..., 1, 2], R[..., 0, 2] - R[..., 2, 0], R[..., 1, 0] - R[..., 0, 1]], -1); return np.degrees(2 * np.arctan2((s * axis).sum(-1), 1 + np.trace(R, axis1=-2, axis2=-1)))
def angle(R): return np.degrees(np.arccos(np.clip((np.trace(R, axis1=-2, axis2=-1) - 1) / 2, -1, 1)))
def turn_only(M): R = M[..., :3, :3]; return R / np.maximum(np.linalg.norm(R, axis=-2, keepdims=True), 1e-9)

class Limb:
    """upper bone, lower bone, hand or foot, in world space over all frames of one motion"""
    def __init__(s, g, M, ids, limit): s.ids = ids; s.S, s.E, s.W = [M[i][:, :3, 3] for i in ids]; s.R = [turn_only(M[i]) for i in ids]; s.d = unit(s.E - s.S), unit(s.W - s.E); s.rest = [unit(g.rest[i][0]) for i in ids[1:]]; s.size = np.linalg.norm(g.rest[ids[1]][0]); s.end = angle(s.R[2][1:] @ tr(s.R[2][:-1])); s.limit = np.maximum(limit, s.end * 1.2)
    def roll(s, k): return twist(s.R[k][1:] @ tr(swing(s.d[k][:-1], s.d[k][1:]) @ s.R[k][:-1]), s.d[k][1:])
    def joint(s):
        """elbow or knee circling round the line from shoulder to wrist"""
        a = unit(s.W - s.S); p = s.E - s.S - a * ((s.E - s.S) * a).sum(1, keepdims=True); r = np.linalg.norm(p, axis=1); q = unit((swing(a[:-1], a[1:]) @ p[:-1, :, None])[..., 0]); n = unit(p[1:]); d = np.degrees(np.arctan2((np.cross(q, n) * a[1:]).sum(1), (q * n).sum(1))); return np.where(np.minimum(r[1:], r[:-1]) > s.size * .06, d, 0)                    # nearly stretched: the direction means nothing
    def smooth(s, k):
        """extra roll per frame for bone k (0 upper, 1 lower): zero at both ends, no step above the limit, as little as possible"""
        D = s.roll(k); F = len(D); soft = s.limit * .78; wrung = lambda a: np.maximum(np.abs(wrap(a)) - 85, 0) ** 2 / 500
        above = twist(tr(s.R[k - 1]) @ s.R[k], s.rest[k - 1][None]) if k else np.zeros(F + 1); below = twist(tr(s.R[k]) @ s.R[k + 1], s.rest[k][None])                             # how far the joints at both ends are wrung already
        cost = .1 * (GRID[None] / 90) ** 2 + .8 * np.maximum(wrung(above[:, None] + GRID) - wrung(above)[:, None], 0) + 1.2 * np.maximum(wrung(below[:, None] - GRID) - wrung(below)[:, None], 0)
        step = GRID[None] - GRID[:, None]; best = np.full(len(GRID), 1e9); best[len(GRID) // 2] = 0; back = np.zeros((F, len(GRID)), int)
        for t in range(F): v = np.abs(D[t] + step); c = best[:, None] + .35 * (v / soft[t]) ** 2 + 30 * np.maximum(v / soft[t] - 1, 0) ** 2; back[t] = c.argmin(0); best = c.min(0) + cost[t + 1]
        i = len(GRID) // 2; o = np.zeros(F + 1)
        for t in range(F - 1, -1, -1): i = back[t, i]; o[t] = GRID[i]
        o[0] = 0; x = np.r_[0, np.cumsum(D)]; y = x + o; near = np.convolve(np.abs(o) > .01, np.ones(9), 'same') > 0; near[[0, -1]] = False
        for _ in range(5): y = np.where(near, np.convolve(np.pad(y, 2, mode='edge'), np.array([1, 4, 6, 4, 1]) / 16, 'valid'), y)                          # the grid has steps of 3 degrees; round the whole turn off, not the correction
        return y - x
def limbs(g, ends):
    for i, n in enumerate(g.names):
        if n.split(':')[-1] in ends and i in g.parent and g.parent[i] in g.parent: yield n, (g.parent[g.parent[i]], g.parent[i], i)
def frames(g, a): F = max(round(g.seconds(a) * FPS), 1); t = np.arange(F + 1) / FPS; L = g.track(a, t); return t, L, g.world(L)
def look(g, ends, limit):
    bad = 0
    for a in g.anims:
        _, _, M = frames(g, a)
        for n, ids in limbs(g, ends):
            l = Limb(g, M, ids, limit)
            for what, d in ((g.names[ids[0]], l.roll(0)), (g.names[ids[1]], l.roll(1)), ('the joint above ' + n + ' itself', l.joint())):
                over = np.abs(d) > l.limit + .05
                if over.any(): k = int(np.argmax(np.abs(d) * over)); bad += 1; print(f"  {a.get('name', '?'):12s} {what}: {abs(d[k]):.0f} deg within one frame at {(k + 1) / FPS:.2f} s ({over.sum()} frames too fast), {n} turned {l.end[k]:.0f}")
    print('  no limb turns over' if not bad else f'  {bad} places'); return bad
def repair(g, ends, limit):
    moved = 0.
    for a in g.anims:
        t, L, M = frames(g, a); new = {}; free = set()
        for n, ids in limbs(g, ends):
            l = Limb(g, M, ids, limit); done = False
            for k in (0, 1):
                if (np.abs(l.roll(k)) > l.limit + .05).any(): l.R[k] = spin(l.d[k], l.smooth(k)) @ l.R[k]; done = True
            if not done: continue
            up = turn_only(M[g.parent[ids[0]]]) if ids[0] in g.parent else np.tile(np.eye(3), (len(t), 1, 1))
            for i, P, R in zip(ids, (up, l.R[0], l.R[1]), l.R): L[i][1] = quat(tr(P) @ R); new[i, 'rotation'] = L[i][1]
            todo = [c for i in ids[:2] for c in g.nodes[i].get('children', []) if c not in ids]; free |= {ids[0], ids[1]}                    # sleeves, bangles and so on follow the arm
            while todo: c = todo.pop(); free.add(c); todo += g.nodes[c].get('children', [])
        if not new: continue
        N = g.world(L); long = max(np.linalg.norm(g.rest[ids[2]][0]) for _, ids in limbs(g, ends)); moved = max([moved] + [np.abs(M[i][:, :3, 3] - N[i][:, :3, 3]).max() / long * 100 for i in range(len(g.nodes)) if i not in free]); g.retrack(a, t, new)
    return moved
if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('file'); p.add_argument('--fix', metavar='OUT'); p.add_argument('--limit', type=float, default=18.); p.add_argument('--ends', default='LeftHand,RightHand,LeftFoot,RightFoot')
    p.add_argument('--fps', type=float, default=30., help='sample rate of the exported action')
    a = p.parse_args()
    if not np.isfinite(a.fps) or not 0 < a.fps <= 1000:
        p.error('Expected fps in (0, 1000]')
    FPS = a.fps; g = Glb(a.file); ends = a.ends.split(',')
    if a.fix and os.path.lexists(a.fix):
        p.error('Choose a new output path for --fix')
    if not g.anims: sys.exit('no motion in this file')
    if not list(limbs(g, ends)): sys.exit('no hands or feet found: name them with --ends')
    bad = look(g, ends, a.limit)
    if a.fix and bad:
        m = repair(g, ends, a.limit); assert m < .1, f'another bone moved by {m:.2f} %'; g.save(a.fix); print(f'repaired -> {a.fix} (hands, feet and props moved at most {m:.4f} % of a lower arm)'); bad = look(Glb(a.fix), ends, a.limit)
    sys.exit(bool(bad))
