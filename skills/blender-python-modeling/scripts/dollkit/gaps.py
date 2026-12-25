#!/usr/bin/env python3
"""Compares a lighter or trimmed file with the complete model through whole motions and shows where something is missing or sticking out.
usage: run.sh gaps.py complete.glb lighter.glb [--motions with_motions.glb] [--picture gaps.jpg] [--ignore Lining] [--every 0.3] [--size 420] [--least 0.02]
Why: "nobody can see these faces" is true for one pose only.  Turn the wrist and the part of a sleeve that was cut away comes into view.  Both files are put into the same pose, seen from the same
18 directions, and every spot is reported where you see another part or material than in the complete model (or nothing), or the same one but clearly deeper.
--least: smallest spot worth telling, in % of the picture of a standing figure.   Parts and materials must have the same names in both files; if they do not (everything merged into one mesh),
only depth is compared, which finds holes but not a lining of the same height that shows through"""
import argparse, ctypes, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dollkit
import cv2, numpy as np
from dollkit import clib
from dollkit.glb import Glb, Skin
from dollkit.io import imwrite

VIEWS = [(y, p) for p in (-20, 10) for y in range(0, 360, 45)] + [(0, 60), (180, 60)]
def camera(yaw, pitch): a, b = np.radians(yaw), np.radians(pitch); back = np.array([np.sin(a) * np.cos(b), np.sin(b), np.cos(a) * np.cos(b)]); right = np.array([np.cos(a), 0, -np.sin(a)]); return np.stack([right, np.cross(back, right), back])          # glTF axes: +y up, +z the way she looks
def see(X, T, R, mid, k, S):
    Q = (X - mid) @ R.T * [k, -k, k] + [S / 2, S / 2, 0]; P = np.ascontiguousarray(Q, np.float32); T = np.ascontiguousarray(T, np.int32); i = np.full((S, S), -1, np.int32); z = np.full((S, S), -1e9, np.float32); c = lambda a: a.ctypes.data_as(ctypes.c_void_p); LIB.depth(S, S, len(T), c(T), c(P), c(i), c(z)); return i, z / k
def shade(X, T, label, i, colour):
    n = np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]); n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]; c = colour[label] * (.62 + .38 * np.abs(n @ [.35, .75, .56]))[:, None]; im = np.full(i.shape + (3,), 250, np.uint8); m = i >= 0; im[m] = np.clip(c[i[m]], 0, 255); return im
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('full'); p.add_argument('light'); p.add_argument('--motions'); p.add_argument('--picture'); p.add_argument('--ignore', default='', help='words: places where the complete model shows such a material do not count'); p.add_argument('--every', type=float, default=.3); p.add_argument('--size', type=int, default=420); p.add_argument('--least', type=float, default=.02); p.add_argument('--deeper', type=float, default=2., help='%% of the height that counts as deeper'); a = p.parse_args()
    global LIB; LIB = clib('depth'); F, L = Skin(Glb(a.full)), Skin(Glb(a.light)); mot = Glb(a.motions) if a.motions else F.g if F.g.anims else L.g; S = a.size; high = np.ptp(F.V[:, 1]); k = S * .80 / high; key = lambda s: s.split('.')[0].split('/')[0] + '/' + s.split('/')[-1].split('.')[0]
    names = sorted({key(x) for x in F.labels + L.labels}); same = len({key(x) for x in L.labels} & {key(x) for x in F.labels}) >= .5 * len({key(x) for x in L.labels}); bones = {j: mot.names[j] for q in mot.j['skins'] for j in q['joints']}; skip = [i for i, x in enumerate(names) if any(q and q.lower() in x.lower() for q in a.ignore.split(','))]; num = lambda s: np.array([names.index(key(x)) for x in s.labels])[s.label]; fl, ll = num(F), num(L); round_ = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(3, S // 110) | 1,) * 2)
    if not same: print('names differ: comparing depth only')
    clips = [(q.get('name', '?'), q) for q in mot.anims] or [('rest', None)]; found = []; count = 0
    for name, q in clips:
        times = np.append(np.arange(0, mot.seconds(q), a.every), mot.seconds(q)) if q else np.zeros(1); M = mot.world(mot.track(q, times) if q else [[x[None] for x in r] for r in mot.rest])
        for f, t in enumerate(times):
            world = {n: M[i][f] for i, n in bones.items()}; X, Y = F.pose(world), L.pose(world); mid = (X.max(0) + X.min(0)) / 2
            for v in VIEWS:
                R = camera(*v); i, z = see(X, F.T, R, mid, k, S); j, y = see(Y, L.T, R, mid, k, S); A = np.where(i >= 0, fl[i], -1); B = np.where(j >= 0, ll[j], -1); count += 1; miss = (i >= 0) & (z - y > high * a.deeper / 100); D = (miss | ((i >= 0) & (A != B) if same else miss)) & ~np.isin(A, skip); D = cv2.morphologyEx(D.astype(np.uint8), cv2.MORPH_OPEN, round_)              # slivers along outlines are ordinary simplification
                if not D.any(): continue
                n, lab, st, ce = cv2.connectedComponentsWithStats(D, connectivity=8)
                for c in range(1, n):
                    if st[c, 4] / S / S * 100 >= a.least:
                        m = lab == c; was = names[np.bincount(A[m]).argmax()]; b = B[m]; now = 'nothing' if (b < 0).mean() > .5 else names[np.bincount(b[b >= 0]).argmax()]; found.append((st[c, 4] / S / S * 100, name, float(t), v, was, now if now != was else 'the same, but deeper', ce[c]))
    print(f'{len(F.T)} triangles against {len(L.T)}, {count} pictures compared'); seen = {}
    for r in sorted(found, key=lambda r: -r[0]): seen.setdefault((r[1], r[4], r[5]), []).append(r)
    for (n, was, now), L_ in seen.items(): r = L_[0]; print(f'  {n:10s} {was} -> {now}: up to {r[0]:.2f} % of the picture at {r[2]:.2f} s from {r[3][0]}/{r[3][1]}, in {len(L_)} pictures')
    if a.picture and seen:
        rng = np.random.default_rng(4); colour = rng.uniform(110, 235, (len(names), 3)); rows = []
        for (n, was, now), L_ in list(seen.items())[:8]:
            _, _, t, v, _, _, c = L_[0]; q = dict(clips)[n]; M = mot.world(mot.track(q, np.array([t])) if q else [[x[None] for x in r] for r in mot.rest]); world = {b: M[i][0] for i, b in bones.items()}; X, Y = F.pose(world), L.pose(world); mid = (X.max(0) + X.min(0)) / 2; R = camera(*v); mid = mid + (R[0] * (c[0] - S / 2) - R[1] * (c[1] - S / 2)) / k; K = k * 4.5; s = 300; i, z = see(X, F.T, R, mid, K, s); j, y = see(Y, L.T, R, mid, K, s); im = [shade(X, F.T, fl, i, colour), shade(Y, L.T, ll, j, colour)]; A = np.where(i >= 0, fl[i], -1); B = np.where(j >= 0, ll[j], -1); d = im[1].copy(); d[((i >= 0) & (z - y > high * a.deeper / 100)) | ((i >= 0) & (A != B) & same)] = (60, 40, 235); r = np.hstack(im + [d]); cv2.putText(r, f'{n} {t:.2f} s  {v[0]}/{v[1]}', (6, 16), 0, .45, (60, 60, 60), 1, cv2.LINE_AA); rows.append(r)
        rows += [np.full_like(rows[0], 255)] * (len(rows) % 2); imwrite(a.picture, np.vstack([np.hstack(rows[i:i + 2]) for i in range(0, len(rows), 2)])); print('wrote', a.picture, '(complete, lighter, differences in red)')
    print('nothing is missing' if not seen else f'{len(seen)} kinds of places to look at'); sys.exit(bool(seen))
if __name__ == '__main__': main()
