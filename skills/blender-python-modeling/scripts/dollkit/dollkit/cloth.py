"""lets the garments hang as real cloth: a sheet cut a little wider than the shape it follows is dropped under gravity until it settles into folds"""
import ctypes, hashlib, os
import numpy as np
from scipy import ndimage as nd
from .geom import *
from . import clib, CACHE
_C = clib('cloth')
_p = lambda a, t: a.ctypes.data_as(ctypes.POINTER(t))
ss = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((np.asarray(x, float) - a) / (b - a), 0, 1))
def samples(me, h):
    """points spread over a mesh no further apart than about h"""
    V = me.V[me.tris()]; e = np.maximum(np.linalg.norm(V[:, 1] - V[:, 0], axis=1), np.maximum(np.linalg.norm(V[:, 2] - V[:, 1], axis=1), np.linalg.norm(V[:, 0] - V[:, 2], axis=1))); n = np.clip(np.ceil(e / h), 1, 60).astype(int); out = []
    for k in np.unique(n):
        i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1), indexing='ij'); g = i + j <= k; a, b = i[g] / k, j[g] / k; T = V[n == k]; out.append((T[:, None, 0] * (1 - a - b)[None, :, None] + T[:, None, 1] * a[None, :, None] + T[:, None, 2] * b[None, :, None]).reshape(-1, 3))
    return np.concatenate(out)
class Volume:
    """signed distance (px) to a solid, on a regular grid"""
    def __init__(s, mask, o, h): s.o = np.asarray(o, float); s.h = float(h); s.S = nd.gaussian_filter((nd.distance_transform_edt(~mask) - nd.distance_transform_edt(mask)).astype(np.float32) * h, .8).astype(np.float32)
    @staticmethod
    def solid(meshes, h=1.6, pad=14):
        """closed meshes, filled"""
        P = np.concatenate([samples(m, h * .7) for m in meshes]); o = P.min(0) - pad; d = np.ceil((P.max(0) + pad - o) / h).astype(int) + 1; M = np.zeros(d, bool); i = np.round((P - o) / h).astype(int); M[i[:, 0], i[:, 1], i[:, 2]] = True; M = nd.binary_closing(M, iterations=1); return Volume(nd.binary_fill_holes(M), o, h)
    @staticmethod
    def envelope(meshes, y0, y1, zc=0., h=1.6, pad=26, grow=0.):
        """everything inside the outermost surface round the vertical axis (0, zc); y0 > y1 are heights"""
        P = np.concatenate([samples(m, 1.2) for m in meshes]); P = P[(P[:, 1] < y0) & (P[:, 1] > y1)]; na = 540; ny = int((y0 - y1) / 1.5) + 1; a = (np.arctan2(P[:, 0], P[:, 2] - zc) % (2 * np.pi)) / (2 * np.pi) * na; r = np.hypot(P[:, 0], P[:, 2] - zc); R = np.zeros((ny, na)); np.maximum.at(R, (np.clip((P[:, 1] - y1) / 1.5, 0, ny - 1).astype(int), a.astype(int) % na), r)
        R = nd.maximum_filter(R, (3, 3), mode=('nearest', 'wrap'));
        for j in range(ny):
            g = R[j] > 0
            if g.any() and not g.all(): R[j] = np.interp(np.arange(na), np.where(g)[0], R[j][g], period=na)
        ok = R.max(1) > 0; R = R[np.clip(np.interp(np.arange(ny), np.where(ok)[0], np.where(ok)[0]).round().astype(int), 0, ny - 1)] + grow; m = R.max() + pad; o = np.array([-m, y1 - 4, zc - m]); d = (np.array([2 * m, y0 - y1 + 8, 2 * m]) / h).astype(int) + 1; X, Yh, Z = np.meshgrid(*[o[i] + h * np.arange(d[i]) for i in range(3)], indexing='ij'); an = (np.arctan2(X, Z - zc) % (2 * np.pi)) / (2 * np.pi) * na
        rr = nd.map_coordinates(np.concatenate([R, R[:, :1]], 1), [np.clip((Yh - y1) / 1.5, 0, ny - 1), an], order=1); return Volume(np.hypot(X, Z - zc) < rr, o, h)
    def mirror(s): v = object.__new__(Volume); v.h = s.h; v.S = np.ascontiguousarray(s.S[::-1]); v.o = s.o * [1, 1, 1]; v.o[0] = -(s.o[0] + (s.S.shape[0] - 1) * s.h); return v
    def __call__(s, P): return nd.map_coordinates(s.S, ((np.asarray(P) - s.o) / s.h).reshape(-1, 3).T, order=1, mode='constant', cval=1e3).reshape(np.shape(P)[:-1])
def low(D, su, sv, closed): return nd.gaussian_filter1d(nd.gaussian_filter1d(D, su, axis=1, mode='wrap' if closed else 'nearest'), sv, axis=0, mode='nearest')
def settle(T, seed, wide, closed=False, pin=None, vol=None, clear=1.5, gravity=(0, -1, 0), g=3200., bend=.10, shear=.12, hold=.22, su=9., sv=2.5, steps=1500, long=0., free=None, name='cloth', smooth=1, damp=.994, push=None):
    """T[nv][nu]: the shape the sheet should follow overall; seed: starting ripple (px along the normal); wide[nv][nu] or [nv]: how much wider the cloth is cut (0.15 = 15 %)
    hold: how strongly the broad shape (not the folds) is kept; pin: bool grid of fixed points"""
    T = np.asarray(T, float); nv, nu = T.shape[:2]; W = np.broadcast_to(np.asarray(wide, float)[:, None] if np.ndim(wide) == 1 else np.asarray(wide, float), (nv, nu)); pin = np.zeros((nv, nu), bool) if pin is None else pin; clear = np.broadcast_to(np.asarray(clear, float), (nv, nu)).ravel().copy(); seed = np.broadcast_to(np.asarray(seed, float), (nv, nu)); G_ = nz(np.array(gravity, float)) * g
    digest = hashlib.sha256()
    digest.update(repr((closed, list(gravity), g, bend, shear, hold, su, sv, steps,
                        long, smooth, damp, 'v5')).encode())
    for field in (T, seed, W, pin, clear, push, vol.S if vol else None,
                  vol.o if vol else None, vol.h if vol else None):
        if field is None:
            digest.update(b'none')
            continue
        data = np.ascontiguousarray(field)
        digest.update(repr((data.shape, data.dtype.str)).encode())
        digest.update(memoryview(data).cast('B'))
    key = digest.hexdigest()[:24]
    f = f'{CACHE}/{name}_{key}.npy'
    if os.path.exists(f): return np.load(f)
    du = (np.roll(T, -1, 1) - np.roll(T, 1, 1)) if closed else np.gradient(T, axis=1); N = nz(np.cross(du, np.gradient(T, axis=0))); id_ = np.arange(nv * nu).reshape(nv, nu); C = []
    def link(a, b, L, k, ty): C.append((np.c_[a.ravel(), b.ravel()], np.asarray(L, float).ravel(), np.full(a.size, k), np.full(a.size, ty, np.int8)))
    r = lambda A, s=1: np.roll(A, -s, 1); cut = (lambda A, s=1: A) if closed else (lambda A, s=1: A[:, :-s]); lu = np.linalg.norm(r(T) - T, axis=2); lv = np.linalg.norm(np.diff(T, axis=0), axis=2) * (1 + long); Lu = lu * (1 + (W + r(W)) / 2); lv_ = lv
    link(id_[:-1], id_[1:], lv_, 1., 0); link(cut(id_), cut(r(id_)), cut(Lu), .9, 0)
    d = np.sqrt(((Lu[:-1] + Lu[1:]) / 2) ** 2 + ((lv_ + r(lv_)) / 2) ** 2); link(cut(id_[:-1]), cut(r(id_[1:])), cut(d), shear, 0); link(cut(r(id_[:-1])), cut(id_[1:]), cut(d), shear, 0)
    link(cut(id_, 2), cut(r(id_, 2), 2), cut(Lu + r(Lu), 2) * .995, bend, 2); link(id_[:-2], id_[2:], (lv_[:-1] + lv_[1:]) * .998, bend * 1.6, 2)
    order = np.random.default_rng(3).permutation(sum(len(c[1]) for c in C)); c = np.concatenate([q[0] for q in C])[order].astype(np.int32); L = np.concatenate([q[1] for q in C])[order]; k = np.concatenate([q[2] for q in C])[order]; ty = np.concatenate([q[3] for q in C])[order]
    c, L, k, ty = map(np.ascontiguousarray, (c, L, k, ty)); x = np.ascontiguousarray((T + N * seed[..., None]).reshape(-1, 3)); v = np.zeros_like(x); w = np.ascontiguousarray(np.where(pin, 0., 1.).ravel()); x[pin.ravel()] = T.reshape(-1, 3)[pin.ravel()]; S = None if vol is None else np.ascontiguousarray(vol.S); D_, I_, B_ = ctypes.c_double, ctypes.c_int, ctypes.c_byte
    chunk = 10; dt = 1 / 720.
    for it in range(steps // chunk):
        gg = np.ascontiguousarray(G_ if push is None else G_ + np.asarray(push) * np.sin(it * .21)); _C.run(len(x), _p(x, D_), _p(v, D_), _p(w, D_), len(L), _p(c, I_), _p(L, D_), _p(k, D_), _p(ty, B_), chunk, D_(dt), _p(gg, D_), D_(damp), None if S is None else _p(S, ctypes.c_float), *((0, 0, 0) if S is None else S.shape), _p(np.ascontiguousarray(np.zeros(3) if vol is None else vol.o), D_), D_(1. if vol is None else vol.h), _p(clear, D_), D_(.25))
        if hold: e = low(x.reshape(nv, nu, 3) - T, su, sv, closed); e[pin] = 0; x -= (hold * e).reshape(-1, 3)
    P = x.reshape(nv, nu, 3)
    for _ in range(3 if hold else 0): e = low(P - T, su, sv, closed); e[pin] = 0; P = P - e * .8          # end exactly on the broad shape
    for _ in range(smooth):
        q = (np.roll(P, 1, 1) + np.roll(P, -1, 1)) / 2 if closed else np.concatenate([P[:, :1], (P[:, 2:] + P[:, :-2]) / 2, P[:, -1:]], 1); q[pin] = P[pin]; P = P * .6 + q * .4; q = np.concatenate([P[:1], (P[2:] + P[:-2]) / 2, P[-1:]]); q[pin] = P[pin]; P = P * .7 + q * .3
    np.save(f, P); return P
def push_out(P, vol, clear, free, su=1.6, sv=2.2, rounds=40):
    """last tidy-up: lift the sheet smoothly wherever it is still closer than `clear` to what lies under it"""
    P = P.copy(); e = np.eye(3) * 1.2
    for _ in range(rounds):
        d = np.clip(clear - vol(P), 0, 3.) * free
        if d.max() < .08: break
        g = nz(np.stack([vol(P + e[i]) - vol(P - e[i]) for i in range(3)], -1)); D = g * d[..., None]; P = P + nd.gaussian_filter(D, (sv, su, 0), mode='nearest') * 1.5
    return P
def relief(P, T, su, sv, closed=False, scale=4.):
    """how far each point stands out of (+) or sinks into (-) the broad shape, about -1..1; used to paint the folds"""
    N = nz(np.cross((np.roll(T, -1, 1) - np.roll(T, 1, 1)) if closed else np.gradient(T, axis=1), np.gradient(T, axis=0))); o = T - T.mean((0, 1)); o[..., 1] = 0; N = N * np.where((N * o).sum() < 0, -1, 1); e = ((P - T) * N).sum(-1); return np.clip((e - low(e[..., None], su, sv, closed)[..., 0]) / scale, -1.3, 1.3)
class Field:
    """a value stored on a cloth grid, read back anywhere on it"""
    def __init__(s, A, closed=False): s.c = closed; A = np.asarray(A, float); s.A = np.concatenate([A, A[:, :1]], 1) if closed else A
    def __call__(s, u, v): u, v = np.broadcast_arrays(np.asarray(u, float), np.asarray(v, float)); u = u % 1. if s.c else np.clip(u, 0, 1); return nd.map_coordinates(s.A, [np.clip(v, 0, 1) * (s.A.shape[0] - 1), u * (s.A.shape[1] - 1)], order=1, mode='nearest')
def tag(fh): fh = np.asarray(fh, float); z = np.zeros_like(fh); return np.stack([z, z, fh, z], -1)
def ripples(pos, length, mean, jitter, seed, closed=True, sharp=0.):
    """irregular ripple -1..1 along a line: fold widths vary around `mean` px"""
    r = np.random.default_rng(seed); n = max(int(round(length / mean)), 2); w = np.clip(r.normal(1, jitter, n), .45, 1.8); e = np.concatenate([[0], np.cumsum(w)]) / w.sum() * length; a = np.interp(np.asarray(pos, float) % length if closed else pos, e, np.arange(n + 1) * 2 * np.pi); amp = np.interp(np.asarray(pos, float) % length if closed else pos, (e[1:] + e[:-1]) / 2, np.clip(r.normal(1, .3, n), .45, 1.6), period=length if closed else None); c = np.cos(a); c = c if not sharp else 1 - 2 * np.exp(-((np.mod(a, 2 * np.pi) - np.pi) / sharp) ** 2); return amp * c
