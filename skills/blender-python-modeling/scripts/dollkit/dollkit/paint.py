"""paint textures point by point: a painter gets position, normal, shade and lock coordinates of every texel and returns its colour"""
import os
import numpy as np
from .geom import *
from .io import imwrite

hx = lambda h: np.array([int(h.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)])
s2l = lambda c: np.where(c <= .04045, c / 12.92, ((np.maximum(c, 0) + .055) / 1.055) ** 2.4)
l2s = lambda c: np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - .055)
ss = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((np.asarray(x, float) - a) / (b - a), 0, 1))
mix = lambda a, b, t: a + (b - a) * np.asarray(t)[..., None]
def ramp(tone, *cols):
    """0..1 -> colour, through the palette (dark to light) sampled from the drawing"""
    C = np.array([hx(c) for c in cols]); x = np.clip(tone, 0, 1) * (len(C) - 1); i = np.minimum(x.astype(int), len(C) - 2); f = (x - i)[..., None]; return C[i] * (1 - f) + C[i + 1] * f

def cloth_tone(D, base=.90, fold=.40, crease=.13, ridge=.04, shade=.55):
    """light cloth: valleys and creases darker, ridges lighter.  D['sc'][...,2] = fold relief from cloth.relief()"""
    fh = D['sc'][..., 2]; return base - fold * ss(.05, 1.1, -fh) - crease * ss(.8, 1.22, -fh) + ridge * ss(.1, 1.05, fh) - shade * np.clip(D['ao'] - .06, 0, 1)

def hair_tone(D, base=.575, line=.44, gloss=None, shade=.7):
    """ink line of constant pixel width along the edge of every lock, a thin light rim beside it, a few combed lines that start and stop.
    gloss(D, seed, a) -> 0..1 adds the highlight"""
    a, t, seed, dark = np.moveaxis(D['sc'], -1, 0); w = np.maximum(D['pt'][..., 0], .8); de = (1 - np.abs(a)) * w; wide = ss(3, 9, w); t = np.clip(t, 0, 1)
    tone = base - .05 * (a * .5 + .5) ** 2 + .04 * np.clip(D['cav'] * 1.4, -1.6, 1) - line * ss(2.2, .8, de) * (.35 + .65 * wide) + .16 * np.exp(-((de - 3.6) / .9) ** 2) * (a < 0) * wide * ss(0, .12, t)
    for k in range(6):
        q = seed * 91.7 * (k + 1) + k * 2.1; c = np.sin(q) * .74; e = .16 + .6 * (np.sin(q * 3.1) * .5 + .5); run = ss(e, e - .16, t) if k % 3 == 1 else ss(e - .1, e + .1, t) if k % 3 == 2 else 1.
        tone = tone - np.exp(-((a - c - .10 * np.sin(t * 3 + k + seed * 9)) * w / (.48 + .16 * np.sin(q * 1.7))) ** 2) * (.17, .13, .13, .09, .09, .09)[k] * run * ss(0, .06, t) * ss(1, .84, t) * (1. if k == 0 else wide)
    if gloss is not None: tone = tone + .6 * gloss(D, seed, a) * (1 - .6 * ss(.66, .96, np.abs(a)))
    return tone - shade * np.clip(D['ao'] - .10, 0, 1) - .2 * dark

def gloss_band(row, centre, up=8., down=5.):
    """soft above, comb-like below.  row = image row of each texel, centre = row of the highlight (number or array)"""
    def f(D, seed, a):
        rag = 11 * np.abs(((a * 1.7 + seed * 7.1) % 1) * 2 - 1) ** 2.2 + 5 * np.abs(((a * 4.3 + seed * 3.7) % 1) * 2 - 1) ** 1.5 - 4 + 4 * np.sin(seed * 43.); d = row(D) - centre; return .8 * ss(-up - 13, -up + 5, d) * ss(down + rag + 1.8, down + rag - 1.6, d) * (.74 + .26 * np.sin(a * 2.2 + seed * 31.) * np.sin(seed * 57. + a * 1.7))
    return f

def bake(name, me, painter, size, base, out, occluders=None, rays=64, pad=5):
    """lay out the uv, work out shade and curvature, paint every texel, write three textures and return the mesh:
    tint/  painted colour divided by the base colour, so a part is recoloured by changing one factor
    color/ the finished colour (for engines without a multiply step)      gray/ the shading alone
    painter(material, D) -> sRGB 0..1; D has P, N, ao (0 open..1 buried), cav, sc, grp, pt.  base: {material: '#rrggbb'} brightest colour"""
    for k, d in (('sc', 4), ('grp', 1), ('pt', 2)):
        if k not in me.A: me.A[k] = np.zeros((len(me.V), d))
    from . import atlas
    W, H = size; dens = atlas.unwrap(me, np.ones(len(me.F), bool), W, H, pad); A = atlas.smooth_attr(me, atlas.ao(me, join(me, *(occluders or [])), rays), 2); C = atlas.cavity(me); N = me.vnormals()
    X = np.concatenate([me.V, N, A[:, None], C[:, None], me.A['sc'], me.A['grp'], me.A['pt']], 1); T = me.tris(); U = me.tri_uv() * [W, H]; U[..., 1] = H - U[..., 1]; M = me.tri_mat(); tint = np.zeros((H, W, 3), np.float32); full = tint.copy(); mask = np.zeros((H, W), np.uint8)
    for m in np.unique(M):
        img, mk = atlas.rasterize(U[M == m], X[T[M == m]], W, H, 1.6); iy, ix = np.where(mk > 0); Z = img[iy, ix].astype(float); D = dict(P=Z[:, :3], N=nz(Z[:, 3:6]), ao=Z[:, 6], cav=Z[:, 7], sc=Z[:, 8:12], grp=Z[:, 12], pt=Z[:, 13:15]); c = np.clip(painter(MATLIST[m], D), 0, 1); r = l2s(np.clip(s2l(c) / s2l(hx(base[MATLIST[m]])), 0, 1)); w = (mask[iy, ix] == 0) | (mk[iy, ix] == 1); tint[iy[w], ix[w]] = r[w]; full[iy[w], ix[w]] = c[w]; mask[iy[w], ix[w]] = 1
    for d, im in (('tint', tint), ('color', full)):
        im, m2 = atlas.dilate(im, mask, 8); im[m2 == 0] = .8; os.makedirs(f'{out}/{d}', exist_ok=True); imwrite(f'{out}/{d}/T_{name}.png', (np.clip(im, 0, 1)[..., ::-1] * 255 + .5).astype(np.uint8))
        if d == 'tint': os.makedirs(f'{out}/gray', exist_ok=True); imwrite(f'{out}/gray/T_{name}_gray.png', (l2s(np.clip(s2l(np.clip(im, 0, 1)) @ np.array([.3, .5, .2]), 0, 1)) * 255 + .5).astype(np.uint8))
    print(f'{name:14s} tris {len(T):6d}  texels per drawing pixel {dens:.2f}'); return me
