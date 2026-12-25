"""Geometry kit.  Everything is modelled in the drawing's own pixels:
x = the character's left (+), y = up, z = towards the viewer of the front view.
Meshes are quads (4th index -1 = triangle) with per-loop uv, one material per face and free per-vertex attributes."""
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator, RectBivariateSpline


# ---------------------------------------------------------------- materials
MATS = {}
MATLIST = []
def mat(name):
    if name not in MATS:
        MATS[name] = len(MATLIST); MATLIST.append(name)
    return MATS[name]

def nz(v, axis=-1, eps=1e-9):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=axis, keepdims=True), eps)

# ---------------------------------------------------------------- mesh container
class Mesh:
    """V verts, F quads (-1 = tri), UV per loop, M material per face, A per-vertex attributes."""
    def __init__(s, V=None, F=None, UV=None, M=None, A=None, S=None):
        s.V = np.zeros((0, 3)) if V is None else np.asarray(V, float)
        s.F = np.zeros((0, 4), int) if F is None else np.asarray(F, int)
        s.UV = np.zeros((len(s.F), 4, 2)) if UV is None else np.asarray(UV, float)
        s.M = np.zeros(len(s.F), int) if M is None else np.asarray(M, int)
        s.A = {} if A is None else dict(A)
        s.S = np.ones(len(s.F), bool) if S is None else np.asarray(S, bool)      # smooth shaded?
    def copy(s): return Mesh(s.V.copy(), s.F.copy(), s.UV.copy(), s.M.copy(), {k: v.copy() for k, v in s.A.items()}, s.S.copy())
    def flat(s): s.S[:] = False; return s
    def add(s, *others):
        for o in others:
            if o is None: continue
            n = len(s.V); m = len(o.V)
            for k in set(s.A) | set(o.A):
                d = (s.A.get(k) if k in s.A else o.A[k]).shape[1]
                a = s.A.get(k, np.zeros((n, d))); b = o.A.get(k, np.zeros((m, d)))
                s.A[k] = np.vstack([a, b])
            F = o.F.copy(); F[F >= 0] += n
            s.V = np.vstack([s.V, o.V]); s.F = np.vstack([s.F, F])
            s.UV = np.concatenate([s.UV, o.UV]); s.M = np.concatenate([s.M, o.M]); s.S = np.concatenate([s.S, o.S])
        return s
    def setm(s, name): s.M[:] = mat(name); return s
    def flip(s):
        q = s.F[:, 3] >= 0
        F = s.F.copy(); UV = s.UV.copy()
        F[q] = s.F[q][:, ::-1]; UV[q] = s.UV[q][:, ::-1]
        t = ~q
        F[t, :3] = s.F[t][:, [2, 1, 0]]; UV[t, :3] = s.UV[t][:, [2, 1, 0]]
        s.F, s.UV = F, UV; return s
    def mirror(s):
        o = s.copy(); o.V[:, 0] *= -1; return o.flip()
    def map(s, fn): s.V = fn(s.V); return s
    def attr(s, k, v):
        v = np.asarray(v, float)
        if v.ndim == 0: v = np.full((len(s.V), 1), float(v))
        if v.ndim == 1 and len(v) != len(s.V): v = np.tile(v, (len(s.V), 1))
        if v.ndim == 1: v = v[:, None]
        s.A[k] = v; return s
    def tris(s):
        q = s.F[:, 3] >= 0
        a = s.F[:, :3]; b = s.F[q][:, [0, 2, 3]]
        return np.vstack([a, b])
    def tri_uv(s):
        q = s.F[:, 3] >= 0
        return np.vstack([s.UV[:, :3], s.UV[q][:, [0, 2, 3]]])
    def tri_mat(s):
        q = s.F[:, 3] >= 0
        return np.concatenate([s.M, s.M[q]])
    def tri_smooth(s):
        q = s.F[:, 3] >= 0
        return np.concatenate([s.S, s.S[q]])
    def vnormals(s, merge=True):
        T = s.tris(); V = s.V
        fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
        N = np.zeros_like(V)
        for i in range(3): np.add.at(N, T[:, i], fn)
        if merge and len(V):
            key = np.round(V, 3)
            _, inv = np.unique(key, axis=0, return_inverse=True)
            inv = inv.ravel(); S = np.zeros((inv.max() + 1, 3)); np.add.at(S, inv, N); N = S[inv]
        return nz(N)

def join(*ms):
    o = Mesh()
    for m in ms:
        if isinstance(m, (list, tuple)): o.add(*m)
        else: o.add(m)
    return o

# ---------------------------------------------------------------- curves
def arclen(P):
    return np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])

def curve(P, n, closed=False, power=0.5):
    """Centripetal cubic spline through P, resampled to n points evenly by arc length.  Returns pts, param in control index units"""
    P = np.asarray(P, float)
    if closed: P = np.vstack([P, P[:1]])
    d = np.maximum(np.linalg.norm(np.diff(P, axis=0), axis=1), 1e-6) ** power
    t = np.concatenate([[0], np.cumsum(d)])
    if len(P) == 2:
        f = lambda s: P[0] + (P[1] - P[0]) * (np.asarray(s)[:, None] / t[-1])
    else:
        cs = CubicSpline(t, P, bc_type='periodic' if closed else 'natural'); f = cs
    s = np.linspace(0, t[-1], 600); Q = f(s); L = arclen(Q)
    si = np.interp(np.linspace(0, L[-1], n + (1 if closed else 0)), L, s)
    if closed: si = si[:-1]
    idx = np.interp(si, t, np.arange(len(P)))
    return f(si), idx

def pch(xs, ys, x):
    xs = np.asarray(xs, float); ys = np.asarray(ys, float); o = np.argsort(xs)
    return PchipInterpolator(xs[o], ys[o], extrapolate=True)(x)

def at(vals, idx):
    """interpolate control values at fractional control index (smooth)"""
    vals = np.asarray(vals, float)
    if vals.ndim == 0: return np.full(len(idx), float(vals))
    if len(vals) == 2: return np.interp(idx, [0, 1], vals)
    k = np.linspace(0, idx.max() if idx.max() > 0 else 1, len(vals)) if len(vals) != int(round(idx.max())) + 1 else np.arange(len(vals))
    return PchipInterpolator(k, vals, axis=0)(idx)

def tangents(P, closed=False):
    if closed: T = np.roll(P, -1, 0) - np.roll(P, 1, 0)
    else: T = np.gradient(P, axis=0)
    return nz(T)

def ptransport(P, n0=None, closed=False):
    """parallel transport frame: returns T,N,B"""
    T = tangents(P, closed); N = np.zeros_like(P)
    if n0 is None:
        n0 = np.array([0, 0, 1.]) if abs(T[0][2]) < .9 else np.array([1., 0, 0])
    n = nz(n0 - T[0] * np.dot(n0, T[0])); N[0] = n
    for i in range(1, len(P)):
        n = n - T[i] * np.dot(n, T[i]); n = n / max(np.linalg.norm(n), 1e-9); N[i] = n
    return T, N, np.cross(T, N)

# ---------------------------------------------------------------- grids
def grid(P, m, closed_u=False, flip=False, uv=(0, 0, 1, 1), attrs=None):
    """P[nv][nu][3] -> quads"""
    P = np.asarray(P, float); nv, nu = P.shape[:2]
    V = P.reshape(-1, 3)
    cu = nu if closed_u else nu - 1
    j, i = np.meshgrid(np.arange(nv - 1), np.arange(cu), indexing='ij'); j = j.ravel(); i = i.ravel()
    i2 = (i + 1) % nu
    F = np.stack([j * nu + i, j * nu + i2, (j + 1) * nu + i2, (j + 1) * nu + i], 1)
    u0, v0, u1, v1 = uv
    U = lambda a: u0 + (u1 - u0) * a / cu; W = lambda b: v0 + (v1 - v0) * b / (nv - 1)
    UV = np.stack([np.stack([U(i), W(j)], 1), np.stack([U(i + 1), W(j)], 1), np.stack([U(i + 1), W(j + 1)], 1), np.stack([U(i), W(j + 1)], 1)], 1)
    me = Mesh(V, F, UV, np.full(len(F), mat(m)))
    if attrs:
        for k, a in attrs.items():
            a = np.asarray(a, float); me.A[k] = a.reshape(nv * nu, -1)
    if flip: me.flip()
    return me

def fan(ring, center, m, flip=False, uv=(0.5, 0.5, 0.02)):
    ring = np.asarray(ring, float); n = len(ring)
    V = np.vstack([ring, center]); i = np.arange(n); i2 = (i + 1) % n
    F = np.stack([i, i2, np.full(n, n), np.full(n, -1)], 1)
    a = 2 * np.pi * np.arange(n + 1) / n
    p = np.stack([uv[0] + uv[2] * np.cos(a), uv[1] + uv[2] * np.sin(a)], 1)
    UV = np.stack([p[:-1], p[1:], np.tile([uv[0], uv[1]], (n, 1)), np.zeros((n, 2))], 1)
    me = Mesh(V, F, UV, np.full(n, mat(m)))
    return me.flip() if flip else me

def loft(R, m, cap0=None, cap1=None, flip=False, uv=(0, 0, 1, 1), attrs=None):
    """closed rings R[nv][nu][3]; caps: None | 'flat' | (dome offset vector)"""
    R = np.asarray(R, float)
    me = grid(R, m, closed_u=True, flip=flip, uv=uv, attrs=attrs)
    if cap0 is not None:
        c = R[0].mean(0) + (0 if isinstance(cap0, str) else np.asarray(cap0, float)); f = fan(R[0], c, m, flip=not flip)
        if attrs: f.A = {k: np.vstack([np.asarray(a, float).reshape(R.shape[0], R.shape[1], -1)[0], np.asarray(a, float).reshape(R.shape[0], R.shape[1], -1)[0].mean(0, keepdims=True)]) for k, a in attrs.items()}
        me.add(f)
    if cap1 is not None:
        c = R[-1].mean(0) + (0 if isinstance(cap1, str) else np.asarray(cap1, float)); f = fan(R[-1], c, m, flip=flip)
        if attrs: f.A = {k: np.vstack([np.asarray(a, float).reshape(R.shape[0], R.shape[1], -1)[-1], np.asarray(a, float).reshape(R.shape[0], R.shape[1], -1)[-1].mean(0, keepdims=True)]) for k, a in attrs.items()}
        me.add(f)
    return weld(me)

def weld(me, tol=1e-4):
    if len(me.V) == 0: return me
    key = np.round(me.V / tol).astype(np.int64)
    _, idx, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel()
    F = me.F.copy(); F[me.F >= 0] = inv[me.F[me.F >= 0]]
    # drop degenerate
    keep = np.ones(len(F), bool)
    F2 = F.copy(); UV = me.UV.copy()
    for k, f in enumerate(F):
        q = [x for x in f if x >= 0]
        if len(set(q)) < 3: keep[k] = False; continue
        if len(q) == 4 and len(set(q)) == 3:
            seen = []; uvs = []
            for a, u in zip(q, me.UV[k]):
                if a not in seen: seen.append(a); uvs.append(u)
            F2[k] = seen + [-1]; UV[k] = np.array(uvs + [[0, 0]])
    o = Mesh(me.V[idx], F2[keep], UV[keep], me.M[keep], {k: v[idx] for k, v in me.A.items()}, me.S[keep])
    return o

# ---------------------------------------------------------------- strands (hair clumps, feathers)
def strand(C, W, H, Nref, m, n=18, top=7, bot=3, bend=0.0, seed=0., tipw=0.02, ridge=0.0, under=0.45, root_round=True, prof=0.8, tip=None, extra=None, pw=2.2, uvrect=(0, 0, 1, 1)):
    """C control points; W half widths; H thickness; Nref outward direction(s) at control pts.  bend: 1/R curvature that wraps the clump round the head"""
    C = np.asarray(C, float); P, idx = curve(C, n)
    w = np.maximum(at(W, idx), tipw); h = np.maximum(at(H, idx), tipw * .6)
    Nr = np.asarray(Nref, float)
    Nr = np.tile(Nr, (n, 1)) if Nr.ndim == 1 else nz(at(Nr, idx))
    T = tangents(P); N = nz(Nr - T * np.sum(Nr * T, 1, keepdims=True)); S = np.cross(N, T)
    bd = at(bend, idx) if np.ndim(bend) else np.full(n, bend)
    a = np.linspace(-1, 1, top) if pw < 2.5 else np.sin(np.linspace(-1, 1, top) * np.pi / 2 * .86) / np.sin(np.pi / 2 * .86); b = np.linspace(1, -1, bot + 2)[1:-1]
    ring = []
    for k in range(n):
        f = (1 - np.abs(a) ** pw) ** prof * (1 + ridge * np.cos(3 * np.pi * a + seed * 7))
        up = P[k] + np.outer(a * w[k], S[k]) + np.outer(h[k] * f - bd[k] * (a * w[k]) ** 2 / 2, N[k])
        g = -(1 - b ** 2) * h[k] * under
        lo = P[k] + np.outer(b * w[k], S[k]) + np.outer(g - bd[k] * (b * w[k]) ** 2 / 2, N[k])
        ring.append(np.vstack([up, lo]))
    R = np.array(ring); nu = top + bot
    t = np.linspace(0, 1, n)
    sc = np.zeros((n, nu, 4)); sc[:, :top, 0] = a; sc[:, top:, 0] = b; sc[..., 1] = t[:, None]; sc[..., 2] = seed; sc[:, top:, 3] = 1
    A = {'sc': sc}
    if tip is not None:
        tv = np.interp(t, np.linspace(0, 1, len(tip)), tip) if np.ndim(tip) else np.full(n, tip)
        A['tip'] = np.repeat(tv[:, None], nu, 1)[..., None]
    if extra:
        for k, v in extra.items(): A[k] = v(P, t, nu)
    # ring order: top runs -S..+S viewed from +N ; orientation outward
    me = loft(R[:, ::-1], m, cap0=(-T[0] * w[0] * .3 if root_round else 'flat'), cap1='flat', attrs={k: v[:, ::-1] for k, v in A.items()}, uv=uvrect)
    return me

def tube(P, r, m, nu=8, closed=False, n=None, n0=None, flat=1.0, cap=True, uv=(0, 0, 1, 1), Nref=None):
    """round/elliptical tube along P. r radius (scalar/array); flat scales the N axis"""
    P = np.asarray(P, float)
    if n: P, idx = curve(P, n, closed); r = at(r, idx) if np.ndim(r) else r
    r = np.full(len(P), r, float) if np.ndim(r) == 0 else np.asarray(r, float)
    if Nref is not None:
        T = tangents(P, closed); Nr = np.asarray(Nref, float); Nr = np.tile(Nr, (len(P), 1)) if Nr.ndim == 1 else Nr
        N = nz(Nr - T * np.sum(Nr * T, 1, keepdims=True)); B = np.cross(T, N)
    else: T, N, B = ptransport(P, n0, closed)
    a = 2 * np.pi * np.arange(nu) / nu
    R = P[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * N[:, None] * flat + np.sin(a)[None, :, None] * B[:, None])
    if closed:
        R = np.vstack([R, R[:1]])
        me = grid(R, m, closed_u=True, uv=uv); return weld(me)
    return loft(R, m, 'flat' if cap else None, 'flat' if cap else None, uv=uv)

def band(P, N, w, h, m, closed=False, off=0.0, nu=5, uv=(0, 0, 1, 1), both=False, round_=0.55, S=None):
    """raised trim strip lying on a surface along P with surface normals N; w half width, h height"""
    P = np.asarray(P, float); N = nz(N); T = tangents(P, closed)
    N = nz(N - T * np.sum(N * T, 1, keepdims=True))
    S = np.cross(N, T) if S is None else nz(S)
    a = np.linspace(-1, 1, nu)
    w = np.broadcast_to(w, (len(P),)); h = np.broadcast_to(h, (len(P),))
    prof = (1 - np.abs(a) ** 3) ** round_
    top = P[:, None] + a[None, :, None] * w[:, None, None] * S[:, None] + (off + prof[None, :, None] * h[:, None, None]) * N[:, None]
    lo = P[:, None] + a[None, ::-1][:, 1:-1, None] * w[:, None, None] * S[:, None] * .9 + (off - (h[:, None, None] if both else 0.3)) * N[:, None]
    R = np.concatenate([top, lo[:, [0, -1]] if nu > 4 else lo], 1)[:, ::-1]
    if closed:
        R = np.vstack([R, R[:1]]); return weld(grid(R, m, closed_u=True, uv=uv))
    return loft(R, m, 'flat', 'flat', uv=uv)

# ---------------------------------------------------------------- sampled surfaces
class Surf:
    """smooth surface from grid P[nv][nu]; evaluates at (u,v) in [0,1]; periodic in u optional"""
    def __init__(s, P, closed_u=False):
        P = np.asarray(P, float); s.closed = closed_u; nv, nu = P.shape[:2]
        if closed_u:
            k = 4; P = np.concatenate([P[:, -k:], P, P[:, :k + 1]], 1); us = np.arange(-k, nu + k + 1) / nu
        else: us = np.linspace(0, 1, nu)
        vs = np.linspace(0, 1, nv)
        s.f = [RectBivariateSpline(vs, us, P[..., i], kx=min(3, nv - 1), ky=3) for i in range(3)]
    def __call__(s, u, v, du=0, dv=0):
        u = np.asarray(u, float); v = np.asarray(v, float)
        if s.closed: u = u % 1.0
        u, v = np.broadcast_arrays(u, v)
        return np.stack([f.ev(v, u, dx=dv, dy=du) for f in s.f], -1)
    def normal(s, u, v):
        return nz(np.cross(s(u, v, du=1), s(u, v, dv=1)))

def sheet(P, m, th=1.2, closed_u=False, lining=None, edge=None, attrs=None, flip=False, both_uv=True):
    """solid cloth sheet: outer surface P, inner surface offset by th along -normal, closed edges.  Outer normal = dU x dV (flip to reverse)"""
    P = np.asarray(P, float); nv, nu = P.shape[:2]
    du = (np.roll(P, -1, 1) - np.roll(P, 1, 1)) if closed_u else np.gradient(P, axis=1)
    dv = np.gradient(P, axis=0); N = nz(np.cross(du, dv))
    if flip: N = -N
    t = th if np.ndim(th) == 0 else np.asarray(th)[..., None]
    Q = P - N * t
    lining = lining or m; edge = edge or m
    o = grid(P, m, closed_u, flip=flip, uv=(0, 0, 1, .48), attrs=attrs)
    i = grid(Q, lining, closed_u, flip=not flip, uv=(0, .52, 1, 1), attrs=attrs)
    parts = [o, i]
    def strip(a, b, fl, at_=None):
        g = grid(np.stack([a, b]), edge, closed_u and len(a) == nu, flip=fl, uv=(0, .485, 1, .515)); parts.append(g)
        if attrs:
            for k, A in attrs.items():
                A_ = np.asarray(A, float).reshape(nv, nu, -1); g.A[k] = np.vstack([at_(A_), at_(A_)])
    strip(P[0], Q[0], not flip, lambda A: A[0]); strip(P[-1], Q[-1], flip, lambda A: A[-1])
    if not closed_u:
        strip(P[:, 0], Q[:, 0], flip, lambda A: A[:, 0]); strip(P[:, -1], Q[:, -1], not flip, lambda A: A[:, -1])
    return weld(join(*parts)), Q, N

# ---------------------------------------------------------------- limbs, sleeves, trouser legs: grown out of the surface they are sewn to
def opening(R, j0, j1, i0, i1, m, uv=(0, 0, 1, 1), round_=1.):
    """closed rings R[nv][nu] with a hole between rows j0..j1 and columns i0..i1 (i may be negative: it wraps round).
    returns (surface, loop): the loop holds the very points of the hole's edge, so whatever starts from it is sewn on, not stuck in.
    round_: 1 = the edge is drawn in to an oval, 0 = a rectangle"""
    R = np.asarray(R, float); nv, nu = R.shape[:2]; g = grid(R, m, closed_u=True, uv=uv); keep = np.ones(len(g.F), bool); cols = np.arange(i0, i1) % nu
    for j in range(j0, j1): keep[j * nu + cols] = False
    g = Mesh(g.V, g.F[keep], g.UV[keep], g.M[keep]); at_ = [(j0, i) for i in range(i0, i1)] + [(j, i1) for j in range(j0, j1)] + [(j1, i) for i in range(i1, i0, -1)] + [(j, i0) for j in range(j1, j0, -1)]
    j, i = np.array(at_, float).T; cj, ci, hj, hi = (j0 + j1) / 2, (i0 + i1) / 2, (j1 - j0) / 2, (i1 - i0) / 2; u, v = (j - cj) / hj, (i - ci) / hi; q = u * np.sqrt(1 - v * v / 2 * round_), v * np.sqrt(1 - u * u / 2 * round_); y, x = cj + q[0] * hj, ci + q[1] * hi
    a, b = np.clip(np.floor(y).astype(int), 0, nv - 2), np.floor(x).astype(int); fy, fx = (y - a)[:, None], (x - b)[:, None]; at2 = lambda p, r: R[p, r % nu]; loop = (at2(a, b) * (1 - fx) + at2(a, b + 1) * fx) * (1 - fy) + (at2(a + 1, b) * (1 - fx) + at2(a + 1, b + 1) * fx) * fy
    g.V = g.V.copy(); g.V[[p * nu + r % nu for p, r in at_]] = loop; return outward(g), loop

def sprout(loop, path, radii, m, n=20, side=(0, 0, 1), blend=.18, cap=None, uv=(0, 0, 1, 1)):
    """a tube that starts on the given loop and turns into round sections along the path.
    radii: one number per path point, or (towards `side`, across) for flat things like a palm.  returns (mesh, distance along the path per point, last ring).
    blend: the first round section comes after this share of the length; up to there straight lines run from the hole to it.  Too short a blend folds the
    underside of a hanging arm into the body: invisible at rest, inside out as soon as the arm goes up"""
    loop = np.asarray(loop, float); path = np.asarray(path, float); radii = np.asarray(radii, float); radii = np.stack([radii, radii], 1) if radii.ndim == 1 else radii; P, idx = curve(path, n); rad = np.stack([at(radii[:, k], idx) for k in (0, 1)], 1); T = tangents(P); N = nz(np.asarray(side, float) - T * (T @ np.asarray(side, float))[:, None]); B = np.cross(T, N)
    q = loop - loop.mean(0); a = np.unwrap(np.arctan2(q @ B[0], q @ N[0])); turn = 1. if a[-1] > a[0] else -1.; even = a[0] + turn * np.linspace(0, 2 * np.pi, len(loop), endpoint=False); even += (a - even).mean(); L = arclen(P); first = int(np.argmax(L >= L[-1] * blend)); ring = lambda k: P[k] + rad[k, 0] * np.cos(even)[:, None] * N[k] + rad[k, 1] * np.sin(even)[:, None] * B[k]
    R = [loop + (ring(first) - loop) * (L[k] / L[first]) if k < first else ring(k) for k in range(n)]
    R = np.array(R); R[0] = loop; me = grid(R, m, closed_u=True, uv=uv, attrs=dict(along=np.repeat(L[:, None], len(loop), 1)))
    if cap is not None: f = fan(R[-1], R[-1].mean(0) + T[-1] * cap, m); f.A['along'] = np.full((len(f.V), 1), L[-1]); me.add(f)
    me = weld(me); me = outward(me, P); return me, me.A.pop('along')[:, 0], R[-1]

def fork(ring, dip=10., nc=5):
    """splits the lowest ring of a trunk (u = 0 at the front, growing to the character's left) into two leg loops that share the seam between the legs"""
    ring = np.asarray(ring, float); h = len(ring) // 2; f, b = ring[0], ring[h]; t = np.linspace(0, 1, nc + 2)[1:-1, None]; seam = b * (1 - t) + f * t; seam[:, 1] -= dip * np.sin(np.pi * t[:, 0]); seam[:, 0] = 0
    return np.vstack([ring[:h + 1], seam]), np.vstack([ring[h:], ring[:1], seam[::-1]])

def outward(me, axis=None):
    """turns the faces so that they look away from the axis (points of a curve) or from the middle"""
    c = me.V[me.F[:, :3]].mean(1); T = me.F[:, :3]; n = np.cross(me.V[T[:, 1]] - me.V[T[:, 0]], me.V[T[:, 2]] - me.V[T[:, 0]]); a = me.V.mean(0)[None] if axis is None else np.asarray(axis, float); o = a[((c[:, None] - a[None]) ** 2).sum(-1).argmin(1)] if axis is not None else a * [1, 0, 1] + c * [0, 1, 0]
    return me.flip() if (n * (c - o)).sum() < 0 else me

def shell(me, th=1.4, lining=None, edge=None):
    """gives an open surface (a garment with sleeves, for example) thickness: an inner side in the lining material and closed hems"""
    me = weld(me); N = me.vnormals(); inner = me.copy(); inner.V = me.V - N * th; inner.flip(); inner.UV = inner.UV + [3., 0]
    if lining: inner.setm(lining)
    use = {}
    for k, f in enumerate(me.F):
        q = [v for v in f if v >= 0]
        for a, b in zip(q, q[1:] + q[:1]): use.setdefault((min(a, b), max(a, b)), []).append((a, b, me.M[k]))
    nxt = {a: (b, m) for v in use.values() if len(v) == 1 for a, b, m in v}; n = len(me.V); F, UV, M = [], [], []; row = 0
    while nxt:
        a = next(iter(nxt)); u = 0.; row += 1
        while a in nxt:
            b, m = nxt.pop(a); l = float(np.linalg.norm(me.V[b] - me.V[a])); F.append([b, a, a + n, b + n]); UV.append([[u + l, 9. * row], [u, 9. * row], [u, 9. * row + th], [u + l, 9. * row + th]]); M.append(mat(edge) if edge else m); u += l; a = b
    out = Mesh(np.vstack([me.V, inner.V]), np.vstack([me.F, np.where(inner.F >= 0, inner.F + n, -1)]), np.concatenate([me.UV, inner.UV]), np.concatenate([me.M, inner.M]), {k: np.vstack([v, v]) for k, v in me.A.items()})
    rim = Mesh(out.V, np.array(F, int).reshape(-1, 4), np.array(UV, float).reshape(-1, 4, 2) + [20., 0], np.array(M, int), out.A); return Mesh(out.V, np.vstack([out.F, rim.F]), np.concatenate([out.UV, rim.UV]), np.concatenate([out.M, rim.M]), out.A)

def rot(axis, deg):
    a = np.radians(deg); x, y, z = nz(np.array(axis, float)); c, s = np.cos(a), np.sin(a); C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s], [y * x * C + z * s, c + y * y * C, y * z * C - x * s], [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])

def frame(z, up=(0, 1, 0)):
    """columns X,Y,Z with Z = z and Y closest to up"""
    z = nz(np.array(z, float)); x = nz(np.cross(up, z)); y = np.cross(z, x); return np.stack([x, y, z], 1)

def place(me, origin, z, up=(0, 1, 0), s=1.0):
    R = frame(z, up); me.V = me.V * s @ R.T + np.asarray(origin, float); return me
