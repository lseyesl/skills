"""hair as broad, flat sheets and tapering locks, traced from the drawing"""
import numpy as np
from .geom import *

ss = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((np.asarray(x, float) - a) / (b - a), 0, 1))

class HairVolume:
    """the overall mass of the hair, measured from the silhouettes.
    table rows: image row, half width (front view), front edge z, back edge z (side view); first row = crown.
    zs: depth of the widest point; nf, nb: how square the cross-section is in front / at the back (2 = ellipse).
    Check nf, nb and zs against the three-quarter view: its outline is the only place that shows the corners."""
    def __init__(s, table, views, zs=0., nf=1.9, nb=2.1, parting=None):
        s.t = np.asarray(table, float); s.v = views; s.zs = zs; s.nf, s.nb = nf, nb; s.part = parting; s.top = s.t[0, 0]
    def wfb(s, py): py = np.clip(py, s.t[0, 0], s.t[-1, 0]); return [pch(s.t[:, 0], s.t[:, i], py) for i in (1, 2, 3)]
    def _f(s, P):
        """implicit volume: < 1 inside; closes just above the crown"""
        x, y, z = np.moveaxis(P, -1, 0); py = s.v.row(y); cap = np.sqrt(np.clip((py - s.top + .8) / .8, 1e-6, 1)); W, F, B = s.wfb(py); fr = z >= s.zs; n = np.where(fr, s.nf, s.nb); d = np.maximum(np.where(fr, F - s.zs, s.zs - B), 1.) * cap
        return (np.abs(x) / (np.maximum(W, 1.) * cap)) ** n + (np.abs(z - s.zs) / d) ** n
    def normal(s, P):
        e = .7; return nz(np.stack([s._f(P + e * v) - s._f(P - e * v) for v in np.eye(3)], -1))
    def onshell(s, P, off=0.):
        """slide points along rays from inside the head until they lie on the volume, then lift them by off"""
        P = np.asarray(P, float); mid = s.t[len(s.t) // 2, 0]; py = s.v.row(P[..., 1]); O = np.stack([0 * py, s.v.Y(np.maximum(py, mid)), np.full(py.shape, s.zs)], -1); D = nz(P - O); r = np.abs(s.t[:, 1:]).max() * 2.5; lo = np.full(py.shape, 1.); hi = np.full(py.shape, r)
        for _ in range(28): m = (lo + hi) / 2; i = s._f(O + D * m[..., None]) < 1; lo = np.where(i, m, lo); hi = np.where(i, hi, m)
        Q = O + D * lo[..., None]; N = s.normal(Q); near = s.v.row(Q[..., 1:2]) < s.top + 6; N = np.where(near, nz(N + 1.5 * D), N); o = np.asarray(off, float) - (s.part(Q) if s.part else 0.); return Q + N * np.broadcast_to(o, py.shape)[..., None], N
    def z_at(s, x, py, off=0., back=False):
        W, F, B = s.wfb(py); q = np.clip(np.abs(x) / (W + off), 0, 1); return s.zs - (s.zs - B + off) * (1 - q ** s.nb) ** (1 / s.nb) if back else s.zs + (F - s.zs + off) * (1 - q ** s.nf) ** (1 / s.nf)
    # a pixel of one view -> the point of the volume it shows
    def from_front(s, px, py, off=0.):
        z = 0.
        for _ in range(8): P = s.v.front(px, py, z); z = float(s.z_at(P[0], s.v.row(P[1]), off))
        return s.v.front(px, py, z)
    def from_back(s, px, py, off=0.):
        z = 0.
        for _ in range(8): P = s.v.back(px, py, z); z = float(s.z_at(P[0], s.v.row(P[1]), off, True))
        return s.v.back(px, py, z)
    def from_side(s, px, py, off=0.):
        x = 0.
        for _ in range(12):
            P = s.v.side(px, py, x); W, F, B = [float(k) for k in s.wfb(s.v.row(P[1]))]; n, d = (s.nf, F - s.zs) if P[2] >= s.zs else (s.nb, s.zs - B); x = .5 * x + .5 * s.v.sf * (W + off) * max(1 - min(abs(P[2] - s.zs) / max(d, 1e-6), 1) ** n, 0) ** (1 / n)
        return s.v.side(px, py, x)
    def cap(s, off=-8., back=None, front=None, n=48, rows=16, m='HairInner'):
        """closed under-shell, so that no scalp shows between the sheets.  back / front: image row where it ends behind and at the forehead"""
        back = back or s.t[-1, 0] * .6 + s.t[0, 0] * .4; front = front or back; th = 2 * np.pi * np.arange(n) / n; end = front + (back - front) * ss(.95, .1, np.cos(th)); R = []
        for t in np.linspace(0, 1, rows):
            y = s.top + 6 + (end - s.top - 6) * t ** 1.3; W, F, B = s.wfb(y); c = np.cos(th); k = np.where(c >= 0, s.nf, s.nb); d = np.where(c >= 0, F - s.zs, s.zs - B) + off; R.append(np.stack([np.sign(np.sin(th)) * (W + off) * np.abs(np.sin(th)) ** (2 / k), s.v.Y(y), s.zs + np.sign(c) * d * np.abs(c) ** (2 / k)], 1))
        r = R[-1]
        for k, dy in ((.9, 1.5), (.6, 9.), (.3, 16.)): q = r.copy(); q[:, 0] *= k; q[:, 2] = s.zs + (q[:, 2] - s.zs) * k; q[:, 1] += dy; R.append(q)
        return loft(np.array(R), m, 'flat', 'flat', flip=True)

    def crown(s, r=6., m='Hair'):
        """a small button under the point where all sheets meet, so that no pinhole is left there"""
        a = 2 * np.pi * np.arange(16) / 16; R = np.array([np.stack([k * r * np.sin(a), np.full(16, s.v.Y(s.top + d)), s.zs + k * r * np.cos(a)], 1) for k, d in ((1.4, 5), (1, 1.6), (.5, .6))]); me = loft(R, m, None, 'flat'); me = me if me.vnormals()[-1, 1] > 0 else me.flip(); return me.attr('sc', [0, .5, .3, 0]).attr('pt', [20., 0])

class Hair:
    """collects locks.  Every lock carries the attributes the painter needs:
    sc = (position across -1..1, position along 0..1, random number of the lock, shade 0..1), pt = (half width in px, 0), grp = your own group number"""
    def __init__(s, volume, m='Hair'): s.vol = volume; s.m = m; s.parts = []; s.k = 0
    def _seed(s): s.k += 1; return (s.k * .6180339) % 1
    def lock(s, pts, H=.17, N=None, n=24, grp=0., dark=0., under=.5, bend=0., hmin=.8, top=9):
        """a tapering lock along a centre line.  pts rows: x, y, z, half width.  H: thickness as a share of the half width"""
        pts = np.asarray(pts, float); C, w = pts[:, :3], np.maximum(pts[:, 3], .02); N = s.vol.normal(C) if N is None else np.asarray(N, float); sd = s._seed(); thin = w.max() < 7.5
        me = strand(C, w, np.maximum(w * H, np.minimum(hmin, w * .9)), N, s.m, n=n, top=5 if thin else top, bot=1 if thin else 2, bend=bend, seed=sd, under=under, prof=.72, pw=2.2 if thin else 3.)
        return s._tag(me, grp, dark, np.interp(me.A['sc'][:, 1], np.linspace(0, 1, 60), np.maximum(at(w, curve(C, 60)[1]), .3)))
    def edges(s, A, B, H=.17, m=15, lift=0., **k):
        """a lock given by its two drawn edges (rows of 3D points).  This is the most faithful way to trace a lock"""
        A, _ = curve(np.asarray(A, float), m); B, _ = curve(np.asarray(B, float), m); C = (A + B) / 2; D = B - A; w = np.linalg.norm(D, axis=1) / 2; S = nz(D); S[w < 1] = S[max(np.argmin(w >= 1) - 1, 0)]; N = nz(np.cross(S, tangents(C))); N *= np.where(np.sum(N * s.vol.normal(C), 1) < 0, -1, 1)[:, None]
        for _ in range(2): N[1:-1] = nz(N[:-2] + 2 * N[1:-1] + N[2:])
        w[-1] = min(w[-1], .15); return s.lock(np.column_stack([C + N * lift, w]), H=H, N=N, **k)
    def sheet(s, A, B, off=0., bulge=1.6, lapA=0., dropA=1.6, dropB=1.6, n=26, m=13, grp=0., dark=0., closed=False, thick=1.5, over=None):
        """a broad sheet lying on the volume between two edges.  Edge A slips under its neighbour (lapA px), edge B lies on top of the next sheet, so
        lay sheets from the topmost to the lowest and give each one a slightly smaller off.  off may be a list along the sheet.
        over(x, y) -> smallest z allowed, e.g. the face surface plus a gap"""
        sd = s._seed(); A, _ = curve(np.asarray(A, float), n); B, _ = curve(np.asarray(B, float), n); a = np.sin(np.linspace(-1, 1, m) * np.pi / 2 * .9) / np.sin(np.pi / 2 * .9); L0 = np.linalg.norm(B - A, axis=1); L = np.maximum(L0, .5); q = (a + 1) / 2; q = q - (lapA / L)[:, None] * np.clip(1 - 2 * q, 0, 1); q = np.clip(q, -.6, 1.6)
        P = A[:, None] * (1 - q[..., None]) + B[:, None] * q[..., None]; k = np.clip(L0 / 16., .02, 1)[:, None]; of = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(off)), off)[:, None] if np.ndim(off) else off
        Q, N = s.vol.onshell(P, of + k * (bulge * (1 - np.abs(a) ** 2.6) - dropA * ss(-.72, -1, a) - dropB * ss(.72, 1, a)))
        if over is not None: Q[..., 2] = np.maximum(Q[..., 2], over(Q[..., 0], Q[..., 1]) + thick * k)
        t = np.repeat(np.linspace(0, 1, n)[:, None], m, 1); sc = np.stack([np.broadcast_to(a, t.shape), t, np.full(t.shape, sd), np.full(t.shape, dark)], -1); hw = np.repeat(np.linalg.norm(Q[:, -1] - Q[:, 0], axis=1)[:, None] / 2, m, 1)[..., None]
        if closed: j = np.array([m - 2, m // 2 + 2, m // 2, m // 2 - 2, 1]); lo = Q[:, j] - N[:, j] * (np.array([.55, 1, 1.1, 1, .55]) * thick * k)[..., None]; sl = sc[:, j].copy(); sl[..., 3] = 1; me = loft(np.concatenate([Q, lo], 1), s.m, 'flat', 'flat', attrs=dict(sc=np.concatenate([sc, sl], 1), hw=np.concatenate([hw, hw[:, j]], 1)))
        else: me = grid(Q, s.m, attrs=dict(sc=sc, hw=hw))
        if np.sum(grid(Q, s.m).vnormals() * N.reshape(-1, 3), 1).mean() < 0: me.flip()
        return s._tag(me, grp, None, me.A.pop('hw')[:, 0])
    def _tag(s, me, grp, dark, hw):
        if dark is not None: me.A['sc'][:, 3] = np.maximum(me.A['sc'][:, 3], dark)
        me.A['pt'] = np.column_stack([hw, 0 * hw]); me.attr('grp', grp); s.parts.append(me); return me
    def mesh(s, *extra): return join(*extra, *s.parts)
