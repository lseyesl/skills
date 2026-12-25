"""one skeleton shared by every part, and weights that always add up to one"""
import numpy as np
from .geom import *
ss = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((np.asarray(x, float) - a) / (b - a), 0, 1))

class Skeleton:
    """bones: (name, parent, head, tail, kind).  Use humanoid names (Hips, Spine, Chest, Neck, Head, LeftUpperArm ...) so engines map them by themselves;
    kind 'sway' marks chains meant for spring bones"""
    def __init__(s): s.bones = []; s.i = {}
    def add(s, name, parent, head, tail, kind='body'):
        assert name not in s.i and (parent is None or parent in s.i), (name, parent); s.i[name] = len(s.bones); s.bones.append((name, parent, np.asarray(head, float), np.asarray(tail, float), kind)); return name
    def both(s, name, parent, head, tail, kind='body'):
        """give the character's left side; the right is mirrored.  A parent written '*UpperArm' also gets the side in front"""
        for side, q in (('Left', 1.), ('Right', -1.)): m = np.array([q, 1, 1]); s.add(side + name, side + parent[1:] if parent.startswith('*') else parent, np.asarray(head) * m, np.asarray(tail) * m, kind)
    def chain(s, name, parent, pts, two_sided=False):
        """a sway chain through the points, bones name1, name2 ..."""
        for k in range(len(pts) - 1):
            p = parent if k == 0 else (f'*{name}{k}' if two_sided else f'{name}{k}'); (s.both if two_sided else s.add)(f'{name}{k + 1}', p, pts[k], pts[k + 1], 'sway')
    def sway_chains(s):
        out = []; sway = {b[0] for b in s.bones if b[4] == 'sway'}; kids = {}
        for n, p, *_ in s.bones: kids.setdefault(p, []).append(n)
        for n, p, *_ in s.bones:
            if n in sway and p not in sway:
                c = [n]
                while True:
                    k = [q for q in kids.get(c[-1], []) if q in sway]
                    if len(k) != 1: break
                    c.append(k[0])
                out.append(c)
        return out

class Weights:
    def __init__(s, skel, n): s.s = skel; s.w = np.zeros((n, len(skel.bones)))
    def add(s, name, v): s.w[:, s.s.i[name]] += v; return s
    def chain(s, name, t, knots, soft, m=1., side=''):
        """blend along a chain; t = coordinate along it (often the image row), knots = where one bone hands over to the next"""
        K = list(knots)
        for k in range(len(K) - 1): a = ss(K[k] - soft, K[k] + soft, t) if k else np.ones_like(t); b = ss(K[k + 1] - soft, K[k + 1] + soft, t) if k < len(K) - 2 else 0 * t; s.add(f'{side}{name}{k + 1}', a * (1 - b) * m)
        return s
    def nearest(s, P, names, soft=6., m=1.):
        """weights from the distance to a few bones: a quick start for limbs, to be refined by hand where joints bend"""
        D = []
        for n in names: _, _, h, t, _ = s.s.bones[s.s.i[n]]; d = t - h; u = np.clip((P - h) @ d / max(d @ d, 1e-9), 0, 1); D.append(np.linalg.norm(P - h - u[:, None] * d, axis=1))
        D = np.array(D); e = np.exp(-(D - D.min(0)) / soft); e /= e.sum(0)
        for n, k in zip(names, e): s.add(n, k * m)
        return s
    def done(s, k=4):
        """keep the k strongest bones per point and normalise"""
        w = np.clip(s.w, 0, None); w[w < 1e-4] = 0; o = np.argsort(-w, 1)[:, k:]; np.put_along_axis(w, o, 0, 1); assert (w.sum(1) > 0).all(), 'a point has no bone'; return w / w.sum(1, keepdims=True)
