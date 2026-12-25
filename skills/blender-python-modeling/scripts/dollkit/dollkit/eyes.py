"""eyes with real depth: a socket cut into the face and a round eyeball inside it.
Painted-on eyes look right from the front and fall flat from the side; these do not."""
import numpy as np
from .geom import *

class Eye:
    """the character's left eye; the right one is mirrored.
    outline: the drawn opening (white + iris) as front-view pixels, closed, in order round the eye
    surf(px[n, 2]) -> points of the uncut face seen at those pixels
    rim: how deep the ball lies behind the lids; dome: how far it rounds out again in the middle (about a tenth of the eye width each)"""
    def __init__(s, outline, surf, rim=3., dome=5.2):
        s.o = np.asarray(outline, float); s.surf = surf; s.rim, s.dome = rim, dome; s.c = s.o.mean(0); R = surf(s.o); s.m = R.mean(0); n = np.linalg.svd(R - s.m)[2][2]; s.n = n * np.sign(n[2]); d = s.o - s.c; s._a = np.arctan2(d[:, 1], d[:, 0]); s._r = np.hypot(*d.T)
    def _radius(s, a): k = np.argsort(s._a); return np.interp(a, s._a[k], s._r[k], period=2 * np.pi)
    def _faces(s, P, nv, nu, want, m):
        j, i = [q.ravel() for q in np.meshgrid(np.arange(nv - 1), np.arange(nu), indexing='ij')]; F = np.stack([j * nu + i, j * nu + (i + 1) % nu, (j + 1) * nu + (i + 1) % nu, (j + 1) * nu + i], 1); n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); bad = np.einsum('ij,ij->i', n, want(P[F].mean(1))) < 0; F[bad] = F[bad][:, ::-1]
        uv = np.stack([np.arctan2(*(P - s.m)[:, [1, 0]].T) / (2 * np.pi), np.repeat(np.linspace(0, 1, nv), nu)], 1); return Mesh(P, F, uv[F], np.full(len(F), mat(m)))
    def cut(s, R, px, skin='Skin', wall='Socket', gap=4., depth=12.):
        """R[nv][nu]: rings of the head from crown to chin, u = 0 at the front and growing towards the character's left; px: their front-view pixels.
        returns (skin with both openings, socket walls)"""
        nv, nu = R.shape[:2]; lo, hi = s.o.min(0) - gap, s.o.max(0) + gap; h = np.arange(0, nu // 2); inside = ((px[:, h] > lo) & (px[:, h] < hi)).all(-1) & (R[:, h, 2] > 0); jj, ii = np.where(inside); j0, j1, i0, i1 = jj.min() - 1, jj.max() + 1, ii.min() - 1, ii.max() + 1; assert i0 >= 0, 'the opening reaches the middle of the face: use a denser grid'
        g = grid(R, skin, closed_u=True); keep = np.ones(len(g.F), bool)
        for j in range(j0, j1): keep[j * nu + np.arange(i0, i1)] = False; keep[j * nu + (nu - 1 - np.arange(i0, i1))] = False
        g = Mesh(g.V, g.F[keep], g.UV[keep], g.M[keep]); loop = [(j0, i) for i in range(i0, i1)] + [(j, i1) for j in range(j0, j1)] + [(j1, i) for i in range(i1, i0, -1)] + [(j, i0) for j in range(j1, j0, -1)]; j, i = np.array(loop).T; B, Bp = R[j, i], px[j, i]; K = len(B); a = np.arctan2(*(Bp - s.c)[:, [1, 0]].T); d = np.stack([np.cos(a), np.sin(a)], 1); O = s.c + d * s._radius(a)[:, None]
        T = (0, .30, .55, .74, .88, .96, 1.); ring = np.concatenate([B] + [s.surf(Bp * (1 - t) + O * t) for t in T[1:]]); face = s._faces(ring, len(T), K, lambda q: np.tile(s.n, (len(q), 1)), skin)
        W = np.concatenate([s.surf(O + d * k) - s.n * z for k, z in ((0, .02), (-.5, .75), (-.3, 2.4), (.9, depth * .5), (3., depth))]); w = s._faces(W, 5, K, lambda q: s.m - s.n * 3 - q, wall); vn = g.vnormals()
        if (vn * (g.V - g.V.mean(0))).sum() < 0: g.flip()
        return weld(join(g, face, face.mirror())), join(w, w.mirror())
    def ball(s, m='Eye', gaze=None):
        """fills the opening evenly, so no gap shows from any side.  uv = position inside the opening's box, for one shared eye texture.
        gaze: front-view pixel of the iris; that spot is turned towards the front so both eyes look straight ahead"""
        t = 2 * np.pi * np.arange(48) / 48; t = np.where(t > np.pi, t - 2 * np.pi, t); r = s._radius(t); r = (np.roll(r, 1) + 2 * r + np.roll(r, -1)) / 4; k = np.array([.06, .16, .27, .38, .49, .60, .70, .80, .90, 1., 1.1, 1.22]); X = s.c + (k[:, None] * r)[..., None] * np.stack([np.cos(t), np.sin(t)], -1); P = (s.surf(X.reshape(-1, 2)) + s.n * np.repeat(s.dome * (1 - k ** 2) - s.rim, 48)[:, None]).reshape(12, 48, 3)
        if gaze is not None:
            g = s.surf(np.array([gaze])) [0]; q = P - g; e = np.linalg.norm(q[..., :2], axis=-1); w = np.clip((s._r.mean() * 1.15 - e) / (s._r.mean() * .45), 0, 1); w = w * w * (3 - 2 * w); ref = np.linalg.lstsq(np.c_[P[:6].reshape(-1, 3)[:, :2] - g[:2], np.ones(288)], P[:6].reshape(-1, 3)[:, 2], rcond=None)[0]; P[..., 2] -= w * .75 * (q[..., :2] @ ref[:2])
        me = loft(P, m, s.n * .1, None); me = me if (me.vnormals() @ s.n).mean() > 0 else me.flip(); lo, hi = s.o.min(0), s.o.max(0); pts = X.reshape(-1, 2); from scipy.spatial import cKDTree
        near = cKDTree(P.reshape(-1, 3)).query(me.V)[1]; uv = np.stack([(pts[near, 0] - lo[0]) / (hi - lo)[0], 1 - (pts[near, 1] - lo[1]) / (hi - lo)[1]], 1); f = me.F; me.UV = np.where((f >= 0)[..., None], uv[np.maximum(f, 0)], 0.); return join(me, me.mirror())
