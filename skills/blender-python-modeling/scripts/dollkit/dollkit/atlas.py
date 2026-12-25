"""uv atlas, texture rasteriser, ambient shade and curvature"""
import ctypes
import cv2, numpy as np, trimesh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from .geom import *
from . import clib
_L = clib('raster')
def rasterize(uvpx, attr, W, H, pad=1.5):
    uvpx = np.ascontiguousarray(uvpx, np.float32); attr = np.ascontiguousarray(attr, np.float32); K = attr.shape[2]; out = np.zeros((H, W, K), np.float32); m = np.zeros((H, W), np.uint8)
    f = lambda a, t: a.ctypes.data_as(ctypes.POINTER(t)); _L.raster(W, H, len(uvpx), f(uvpx, ctypes.c_float), f(attr, ctypes.c_float), K, f(out, ctypes.c_float), f(m, ctypes.c_ubyte), ctypes.c_float(pad)); return out, m
def charts(me, faces):
    """connected components in (vertex, uv) space"""
    F = me.F[faces]; UV = me.UV[faces]; ok = F >= 0; key = np.concatenate([F[ok][:, None].astype(float), np.round(UV[ok], 5)], 1); _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
    idx = np.full(F.shape, -1); idx[ok] = inv; n = inv.max() + 1; a, b = [], []
    for k in range(1, 4): s = idx[:, k] >= 0; a.append(idx[s, 0]); b.append(idx[s, k])
    a = np.concatenate(a); b = np.concatenate(b); _, lab = connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(n, n)), directed=False); return lab[idx[:, 0]]
def chart_scale(me, fs):
    """3-D length per uv unit along u and v"""
    F = me.F[fs]; UV = me.UV[fs]; V = me.V; su = []; sv = []; wu = []; wv = []
    for i in range(4):
        j = (i + 1) % 4; ok = (F[:, i] >= 0) & (F[:, j] >= 0); d = np.abs(UV[ok, j] - UV[ok, i]); L = np.linalg.norm(V[F[ok, j]] - V[F[ok, i]], axis=1)
        a = (d[:, 0] > 1e-7) & (d[:, 1] < d[:, 0] * .15); su.append(L[a] / d[a, 0]); b = (d[:, 1] > 1e-7) & (d[:, 0] < d[:, 1] * .15); sv.append(L[b] / d[b, 1])
    su = np.concatenate(su); sv = np.concatenate(sv); A = np.concatenate([su, sv]); f = lambda q: float(np.percentile(q, 70)) if len(q) else (float(np.median(A)) if len(A) else 1.); return max(f(su), 1e-6), max(f(sv), 1e-6)
def pack(sizes, W, H, pad):
    """put rectangles (px) into W x H, each into the free space it fits most snugly, turned by 90 degrees if that is better.
    returns (x, y, turned) per rectangle, or None when they do not fit"""
    R = np.ceil(np.asarray(sizes, float)) + pad; free = np.array([[pad, pad, W, H]], float); pos = [None] * len(R)       # free spaces as x0 y0 x1 y1; they may overlap
    if R.prod(1).sum() > W * H: return None
    for i in np.argsort(-(R.max(1) * 1e4 + R.min(1))):
        fw, fh = free[:, 2] - free[:, 0], free[:, 3] - free[:, 1]; best = None
        for turned, (w, h) in enumerate((R[i], R[i][::-1])):
            ok = (fw >= w) & (fh >= h)
            if ok.any():
                score = np.where(ok, np.minimum(fw - w, fh - h) + 1e-3 * np.maximum(fw - w, fh - h), 1e9); k = int(score.argmin())
                if best is None or score[k] < best[0]: best = (score[k], k, bool(turned), w, h)
        if best is None: return None
        _, k, turned, w, h = best; x, y = free[k, :2]; pos[i] = (x, y, turned); X, Y = x + w, y + h
        hit = (free[:, 0] < X) & (free[:, 2] > x) & (free[:, 1] < Y) & (free[:, 3] > y); new = []
        for x0, y0, x1, y1 in free[hit]:
            if x0 < x: new.append((x0, y0, x, y1))
            if x1 > X: new.append((X, y0, x1, y1))
            if y0 < y: new.append((x0, y0, x1, y))
            if y1 > Y: new.append((x0, Y, x1, y1))
        free = np.vstack([free[~hit]] + ([np.array(new)] if new else [])); free = free[(free[:, 2] - free[:, 0] > pad) & (free[:, 3] - free[:, 1] > pad)]
        if new and len(free) > 1:                                                      # forget spaces that lie inside another one
            f = np.unique(free, axis=0); inside = (f[:, None, :2] >= f[None, :, :2]).all(-1) & (f[:, None, 2:] <= f[None, :, 2:]).all(-1); np.fill_diagonal(inside, False); free = f[~inside.any(1)]
        if not len(free): free = np.zeros((1, 4))
    return pos
def unwrap(me, sel, W, H, pad=5, weight=None):
    """re-lay the uv of faces `sel` into one non-overlapping atlas.  returns texel density"""
    fs = np.where(sel)[0]; lab = charts(me, fs); n = lab.max() + 1; dims = []; info = []
    for c in range(n):
        g = fs[lab == c]; ok = me.F[g] >= 0; uv = me.UV[g][ok]; lo = uv.min(0); hi = uv.max(0); su, sv = chart_scale(me, g); w = 1. if weight is None else weight(me, g); dims.append(((hi[0] - lo[0]) * su * w, (hi[1] - lo[1]) * sv * w)); info.append((g, lo, hi))
    dims = np.maximum(np.array(dims), .4); a, b = .02, 40.; best = None
    for _ in range(26):
        d = (a * b) ** .5; r = pack([tuple(np.maximum(x * d, 2.)) for x in dims], W, H, pad)
        if r is None: b = d
        else: a = d; best = (d, r)
    d, r = best
    for (g, lo, hi), (x, y, rot_), dm in zip(info, r, dims):
        w, h = np.maximum(dm * d, 2.); q = (me.UV[g] - lo) / np.maximum(hi - lo, 1e-9); u, v = q[..., 0], q[..., 1]
        if rot_: X, Z = x + v * h, y + (1 - u) * w
        else: X, Z = x + u * w, y + v * h
        me.UV[g] = np.stack([X / W, Z / H], -1)
    return d
def _hits(V, T):
    """ray caster: origins, directions -> (which rays hit, distance).  Embree when it is there, otherwise Blender's own (slower, same result)"""
    try:
        import embreex; tm = trimesh.Trimesh(V, T, process=False); assert 'embree' in type(tm.ray).__module__
        def f(O, D):
            i = tm.ray.intersects_first(O, D); h = i >= 0; t = tm.triangles[i[h]]; n = tm.face_normals[i[h]]; k = np.einsum('ij,ij->i', D[h], n); return h, np.einsum('ij,ij->i', t[:, 0] - O[h], n) / np.where(np.abs(k) < 1e-6, 1e-6, k)
    except (ImportError, AssertionError):
        from mathutils import Vector; from mathutils.bvhtree import BVHTree; tree = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(map(int, t)) for t in T])
        def f(O, D): d = [tree.ray_cast(Vector(o), Vector(q), 1e4)[3] for o, q in zip(O.tolist(), D.tolist())]; h = np.array([x is not None for x in d]); return h, np.array([x for x in d if x is not None], float)
    return f
def ao(me, occ, rays=72, dist=34., bias=.35, seed=1):
    """soft self-occlusion per vertex (0 open .. 1 buried)"""
    V = me.V; N = me.vnormals(); cast = _hits(occ.V, occ.tris()); rng = np.random.default_rng(seed); acc = np.zeros(len(V)); t = np.where(np.abs(N[:, :1]) > .9, np.array([[0, 1., 0]]), np.array([[1., 0, 0]])); a = nz(np.cross(N, t)); b = np.cross(N, a)
    for k in range(rays):
        u1 = (k + .5) / rays; ph = k * 2.399963 + rng.uniform(0, 6.283, len(V)) * .35; r = np.sqrt(u1); D = a * (r * np.cos(ph))[:, None] + b * (r * np.sin(ph))[:, None] + N * np.sqrt(1 - u1); O = V + N * bias
        h, d = cast(O, D); acc[h] += np.clip(1 - d / dist, 0, 1)
    return acc / rays
def cavity(me, it=3):
    """signed curvature-ish: + on ridges, - in creases (px)"""
    T = me.tris(); V = me.V; n = len(V); e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); e = np.vstack([e, e[:, ::-1]]); A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr(); A.data[:] = 1; deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1); N = me.vnormals(); S = V.copy()
    for _ in range(it): S = (A @ S) / deg[:, None]
    return np.einsum('ij,ij->i', V - S, N)
def smooth_attr(me, x, it=2):
    T = me.tris(); n = len(me.V); e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); e = np.vstack([e, e[:, ::-1]]); A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr(); A.data[:] = 1; deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)
    for _ in range(it): x = .5 * x + .5 * (A @ x) / deg
    return x
def dilate(img, mask, it=6):
    m = (mask > 0).astype(np.float32); im = img * m[..., None]
    for _ in range(it):
        k = np.ones((3, 3), np.float32); s = cv2.filter2D(im, -1, k, borderType=cv2.BORDER_CONSTANT); w = cv2.filter2D(m, -1, k, borderType=cv2.BORDER_CONSTANT); add = (m == 0) & (w > 0); im[add] = s[add] / w[add][:, None]; m[add] = 1
    return im, m
