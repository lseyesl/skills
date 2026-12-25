#!/usr/bin/env python3
"""A plain little person: arms, sleeves that are sewn to the armholes, two tops to swap, boots that hide the feet, a prop for the hand, three motions.
Like the mascot it draws its own turnaround.  Here the tables below play the part of what you would read off a real drawing (see references/measuring.md).
usage: run.sh example_person.py out_folder      (about a minute)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dollkit      # adds the packages
import cv2, numpy as np
from dollkit import cloth, hair, paint, rig, views
from dollkit.eyes import Eye
from dollkit.geom import *
from dollkit.io import imwrite, jsave
from dollkit.paint import cloth_tone, gloss_band, hair_tone, hx, mix, ramp, ss

OUT = sys.argv[1] if len(sys.argv) > 1 else 'person_out'; WORK = OUT + '/work'; os.makedirs(WORK, exist_ok=True); GROUND = 580

# ================================================================ what was read off the drawing.  rows from top to bottom: image row, half width, front edge z, back edge z
HEAD = np.array([(62, 5, 6, -8), (65, 26, 24, -32), (77, 48, 45, -56), (100, 64, 60, -70), (125, 71, 66, -75), (150, 73, 66, -74), (165, 72, 65, -69), (178, 69, 65, -60), (190, 62, 64, -49), (200, 52, 62, -38), (208, 40, 58, -27), (214, 28, 51, -16), (219, 15, 38, -4), (222, 4, 22, 10)], float)
TRUNK = np.array([(204, 16, 13, -18), (228, 17, 14, -19), (236, 21, 16, -20), (243, 33, 19, -22), (252, 43, 23, -25), (270, 45, 27, -27), (300, 43, 28, -25), (332, 41, 28, -24), (360, 47, 30, -30), (386, 49, 30, -31)], float)
TUNIC = np.array([(240, 31, 23, -28), (246, 40, 24, -28), (254, 47, 28, -31), (270, 50, 33, -33), (300, 48, 34, -31), (332, 47, 34, -30), (356, 56, 39, -38), (384, 65, 46, -46), (414, 73, 53, -54)], float)
COAT = np.array([(240, 32, 24, -29), (246, 41, 25, -29), (254, 47, 29, -32), (270, 51, 34, -34), (300, 50, 36, -33), (340, 54, 39, -38), (400, 68, 50, -51), (468, 84, 63, -66)], float)
BOOT = np.array([(490, 21, 20, -21), (520, 20, 20, -22), (546, 20, 24, -23), (560, 22, 40, -23), (572, 23, 46, -23), (580, 22, 44, -22)], float)
FOOT = np.array([(545, 14, 14, -15), (556, 15, 22, -16), (566, 17, 36, -17), (574, 17, 40, -17), (578, 15, 38, -15)], float)
HAIR = np.array([(48, 10, 12, -16), (52, 34, 34, -42), (62, 52, 50, -62), (80, 69, 65, -78), (110, 81, 76, -87), (145, 84, 77, -87), (180, 83, 74, -84), (210, 80, 66, -79), (232, 74, 56, -70)], float)
FRINGE = np.array([(0, 137), (17, 143), (34, 137), (50, 150), (62, 196), (84, 214), (118, 224), (150, 229), (184, 231)], float)          # angle round the head (0 = front) -> lowest row of the hair
SHOULDER, ELBOW, WRIST = np.array([43., 263, -3]), np.array([79., 318, -4]), np.array([112., 372, 2]); LEG = 23.                      # x, row, z
ARM_R, SLEEVE_R = (14, 12.5, 11), (20, 18, 19)
EYE = (30., 160., 12., 15.)                                                                                                         # middle x, row, half width, half height
col = lambda T, r: [np.interp(r, T[:, 0], T[:, k]) for k in (1, 2, 3)] if np.ndim(r) == 0 else [pch(T[:, 0], T[:, k], np.clip(r, T[0, 0], T[-1, 0])) for k in (1, 2, 3)]
one = lambda T, r: [float(q[0]) for q in col(T, np.array([r]))]
SKIN, HAIRC, GREEN, DARK, CREAM, SHORTS = '#f7d3b8', '#a8623e', '#5e9b7a', '#7a5238', '#fbf3e2', '#7d86a6'

# ================================================================ 0. the drawing
def draw():
    im = np.full((620, 1200, 3), 255, np.uint8); c = lambda h: tuple(int(v * 255) for v in hx(h)[::-1])
    def body(T, cx, view, h, r0=None, r1=None, dx=0.):
        r = np.linspace(r0 or T[0, 0], r1 or T[-1, 0], 160); w, f, b = col(T, r); L, R = (cx - dx - w, cx - dx + w) if view != 'side' else (cx - f, cx - b); cv2.fillPoly(im, [np.r_[np.c_[L, r], np.c_[R, r][::-1]].round().astype(np.int32)], c(h), cv2.LINE_AA)
    def arm(cx, view, h, radii, s0, s1):
        P, k = curve(np.array([SHOULDER, ELBOW, WRIST]), 60); q = np.interp(k, [0, 1, 2], radii); m = slice(int(60 * s0), int(60 * s1))
        for sg in ((1, -1) if view != 'side' else (1,)):
            if s0 == 0 and view != 'side': cv2.circle(im, (int(cx + sg * P[1, 0]), int(P[1, 1]) + 1), int(radii[0]) - 1, c(h), -1, cv2.LINE_AA)
            X = np.c_[cx + sg * P[:, 0], P[:, 1]] if view != 'side' else np.c_[cx - P[:, 2], P[:, 1]]; t = tangents(np.c_[X, 0 * X[:, 0]])[:, :2]; n = np.c_[-t[:, 1], t[:, 0]]; cv2.fillPoly(im, [np.r_[(X + n * q[:, None])[m], (X - n * q[:, None])[m][::-1]].round().astype(np.int32)], c(h), cv2.LINE_AA)
            if s1 == 1: e = X[-1] + t[-1] * 13; cv2.ellipse(im, tuple(int(v) for v in e.round()), (20, 13 if view != 'side' else 9), float(np.degrees(np.arctan2(t[-1, 1], t[-1, 0]))), 0, 360, c(SKIN), -1, cv2.LINE_AA) if h == SKIN else None
    for cx, view in ((200, 'front'), (600, 'side'), (1000, 'back')):
        if view == 'front': body(HAIR, cx, view, '#7d4a31', 140, 226)                                                            # the inside of the hair, behind the neck
        for dx in ((LEG, -LEG) if view != 'side' else (0,)): body(np.array([(384, 24, 27, -28), (440, 19, 18, -20), (500, 15, 15, -16)], float), cx, view, SKIN, dx=dx); body(BOOT, cx, view, DARK, dx=dx)
        body(TRUNK, cx, view, SKIN, r1=250)
        if view != 'side': arm(cx, view, SKIN, ARM_R, .3, 1); arm(cx, view, GREEN, SLEEVE_R, 0, .9); arm(cx, view, CREAM, SLEEVE_R, .83, .9)
        body(TUNIC, cx, view, GREEN); body(TUNIC, cx, view, CREAM, 406, 414); body(TUNIC, cx, view, DARK, 326, 337)
        if view == 'side': arm(cx, view, SKIN, ARM_R, .3, 1); arm(cx, view, '#558f70', SLEEVE_R, 0, .9); arm(cx, view, CREAM, SLEEVE_R, .83, .9)
        body(HEAD, cx, view, SKIN); r = np.linspace(48, 231, 200); w, f, b = col(HAIR, r); a = np.interp(r, FRINGE[1:, 1], FRINGE[1:, 0], left=0); a = np.where(r < 143, 0, a)
        poly = lambda L, R, k=slice(None): cv2.fillPoly(im, [np.r_[np.c_[L, r][k], np.c_[R, r][k][::-1]].round().astype(np.int32)], c(HAIRC), cv2.LINE_AA)
        if view == 'back': poly(cx - w, cx + w)
        elif view == 'side': poly(cx - f * np.cos(np.radians(np.clip(a, 0, 180))) * np.where(a > 90, -b / f, 1), cx - b)
        else:
            k = r < 143; poly(cx - w, cx + w, k); s = w * np.sin(np.radians(np.minimum(a, 90))); poly(cx - w, cx - s, ~k); poly(cx + s, cx + w, ~k)
            for sg in (1, -1): cv2.ellipse(im, (int(cx + sg * EYE[0]), int(EYE[1])), (int(EYE[2]), int(EYE[3])), 0, 0, 360, c('#4a3428'), -1, cv2.LINE_AA)
            cv2.ellipse(im, (cx, 190), (7, 5), 0, 15, 165, c('#a4523f'), 2, cv2.LINE_AA)
        if view == 'side': cv2.ellipse(im, (int(cx - 57), int(EYE[1])), (5, int(EYE[3])), 0, 0, 360, c('#4a3428'), -1, cv2.LINE_AA)
    imwrite(WORK + '/turnaround.png', im)
draw(); box = lambda cx: [cx - 170, 30, cx + 170, 600]
CFG = dict(image='turnaround.png', ground=GROUND, scale=.002, dist=None, eye=310, side_faces='left', views=dict(front=dict(cx=200, yaw=0, box=box(200)), side=dict(cx=600, yaw=90, box=box(600)), back=dict(cx=1000, yaw=180, box=box(1000)))); jsave(WORK + '/views.json', CFG); V = views.Views.load(WORK + '/views.json')
at3 = lambda p: np.array([p[0], float(V.Y(p[1])), p[2]]); row = lambda me: V.row(me.V[:, 1])

# ================================================================ 1. head: rings from crown to chin; nose, eye sockets and cheeks are part of the surface
th = 2 * np.pi * np.arange(96) / 96; th = th - .34 * np.sin(th)
def bumps(x, r): return 6. * np.exp(-(x / 5.5) ** 2 - ((r - 178) / 6.) ** 2) - 2.5 * np.exp(-((np.abs(x) - 30) / 15.) ** 2 - ((r - 160) / 13.) ** 2) + 1.6 * np.exp(-((np.abs(x) - 36) / 15.) ** 2 - ((r - 184) / 11.) ** 2) + 1.4 * np.exp(-(x / 13.) ** 2 - ((r - 206) / 6.) ** 2)
def head_ring(r):
    w, f, b = one(HEAD, r); s, k = np.sin(th), np.cos(th); x = w * np.sign(s) * np.abs(s) ** .94; z = np.where(k > 0, f, -b) * np.sign(k) * np.abs(k) ** .94; z = z + np.where(k > 0, bumps(x, r) * np.clip(k * 3, 0, 1), 0); return np.stack([x, np.full(96, float(V.Y(r))), z], 1)
rows = np.concatenate([np.linspace(62, 140, 26), np.linspace(143, 200, 34), np.linspace(202, 222, 14)]); H = np.array([head_ring(r) for r in rows]); px = np.stack([V.cx + H[..., 0], V.row(H[..., 1])], -1)
def face(p):                                                        # front-view pixel -> point of the face
    p = np.asarray(p, float); x = p[:, 0] - V.cx; w, f, _ = col(HEAD, p[:, 1]); s = np.clip(np.abs(x / w), 0, .999) ** (1 / .94); z = f * np.sqrt(1 - s ** 2) ** .94; return np.stack([x, V.Y(p[:, 1]), z + bumps(x, p[:, 1])], 1)
t = np.linspace(0, 2 * np.pi, 40, endpoint=False); lid = np.stack([V.cx + EYE[0] + EYE[2] * np.cos(t), EYE[1] + EYE[3] * np.sin(t)], 1); eye = Eye(lid, face, rim=2.2, dome=3.4); skin, wall = eye.cut(H, px, 'Skin', gap=3.); balls = eye.ball(gaze=(V.cx + EYE[0], EYE[1]))
head = join(weld(join(skin, outward(fan(H[0], H[0].mean(0) + [0, 1, 0], 'Skin'), [[0, V.Y(90), 0]]), outward(fan(H[-1], H[-1].mean(0) - [0, 1, 0], 'Skin'), [[0, V.Y(190), 0]]))), wall)
a = np.radians(np.linspace(196, 352, 9)); lash = face(np.stack([V.cx + EYE[0] + (EYE[2] + 1) * np.cos(a), EYE[1] + (EYE[3] + 1) * np.sin(a)], 1)) + [0, 0, 1.6]; lash = strand(lash, [.5, 1.6, 2.2, 2.6, 1.8], 1.2, [0, 0, 1.], 'Lash', n=22); balls = join(balls, lash, lash.mirror())

# ================================================================ 2. body: one surface, arms and legs grown out of the trunk; hands and feet are cut off as parts of their own
NU, ARMHOLE = 48, (4, 11, 9, 15)                                     # columns; rows and columns of the hole for the arm (column 12 = straight to the side)
path = lambda *p: np.array([at3(q) for q in p])
def rings(T, rows, nu, flat=2.): g = 2 * np.pi * np.arange(nu) / nu; q = np.array([one(T, r) for r in rows]); return np.array([np.stack([w * np.sign(np.sin(g)) * np.abs(np.sin(g)) ** (2 / flat), np.full(nu, float(V.Y(r))), np.where(np.cos(g) > 0, f, -b) * np.sign(np.cos(g)) * np.abs(np.cos(g)) ** (2 / flat)], 1) for r, (w, f, b) in zip(rows, q)])
def two(me): return join(me, me.mirror())
trunk_rows = np.r_[204, 220, 234, 241, np.linspace(247, 290, 9), np.linspace(298, 386, 12)]; R = rings(TRUNK, trunk_rows, NU); trunk, hole = opening(R, *ARMHOLE, 'Shirt'); gone = trunk.V[trunk.F[:, :3]][..., 0].mean(1) < 0; half = Mesh(trunk.V, trunk.F[~gone], trunk.UV[~gone], trunk.M[~gone]); trunk = weld(two(half))                        # left half, mirrored: both sides are exactly alike
arm, along, wrist = sprout(hole, path(SHOULDER, ELBOW, WRIST), ARM_R, 'Skin', n=22, blend=.36); arm.attr('arm', along + 1); sleeve_end = along[arm.F[:, :3]].mean(1) < 38; arm.M[sleeve_end] = mat('Shirt')
legL, _ = fork(R[-1]); leg, down, ankle = sprout(legL, path((LEG, 390, 0), (LEG - 1, 450, -1), (LEG, 545, 0)), (25, 19, 14), 'Skin', n=22, blend=.3); leg.attr('leg', down + 1); leg.M[down[leg.F[:, :3]].mean(1) < 40] = mat('Shorts')
trunk.M[V.row(trunk.V[trunk.F[:, :3]][..., 1]).mean(1) > 336] = mat('Shorts'); trunk.M[V.row(trunk.V[trunk.F[:, :3]][..., 1]).mean(1) < 238] = mat('Skin'); body = weld(join(trunk, two(arm), two(leg)))
ax = nz(at3(WRIST) - at3(ELBOW)); inward = nz(np.cross([0, 0, 1.], ax)); inward = inward if inward[0] < 0 else -inward; tip = at3(WRIST) + ax * 34
hand, along, _ = sprout(wrist, [at3(WRIST), at3(WRIST) + ax * 9, at3(WRIST) + ax * 21, tip - ax * 3, tip], [(11, 11), (14, 9.5), (14.5, 8.5), (10, 6.5), (4, 3)], 'Skin', n=16, blend=.3, cap=.6); hand.attr('arm', along + 1); thumb = strand([at3(WRIST) + ax * 5 + [0, 0, 7], at3(WRIST) + ax * 13 + inward * 3 + [0, 0, 16], at3(WRIST) + ax * 22 + inward * 6 + [0, 0, 18]], [5, 5.2, 4.2, 1.5], [5, 5, 4, 1.5], inward, 'Skin', n=12, under=.9, pw=2.); hand = join(hand, outward(thumb, thumb.V.mean(0)[None]).attr('arm', 99.)); hands = two(hand)
def shoe(T, m, top, dx, lift=0.):
    g = np.arctan2(top[:, 0] - dx, top[:, 2]); Q = [np.stack([dx + w * np.sin(g), np.full(len(g), float(V.Y(r))), np.where(np.cos(g) > 0, f, -b) * np.cos(g)], 1) for r in np.linspace(T[0, 0], T[-1, 0], 16) for w, f, b in [one(T, r)]]
    if lift == 0: Q[0] = top
    me = weld(join(grid(np.array(Q), m, closed_u=True), fan(Q[-1], Q[-1].mean(0), m))); return outward(me, [[dx, V.Y(r), 4] for r in np.linspace(T[0, 0], T[-1, 0], 12)])
feet = two(shoe(FOOT, 'Skin', ankle, LEG)); boots = two(shell(shoe(BOOT, 'Boot', ankle, LEG, 1), 1.5, 'BootLining'))

# ================================================================ 3. hair, as in the mascot
vol = hair.HairVolume(HAIR, V, zs=-4, nf=2, nb=2); h = hair.Hair(vol); start = lambda x, z: [x, float(V.Y(48.5)), z]; steps = lambda deg, y1: [vol.onshell(np.array([np.sin(np.radians(deg)) * 60, float(V.Y(y)), np.cos(np.radians(deg)) * 60]))[0] for y in np.linspace(60, y1, 8)]
clear = lambda x, y: face(np.stack([V.cx + np.ravel(x), V.row(np.ravel(y))], 1))[:, 2].reshape(np.shape(x)) + 2                         # the fringe never sinks into the forehead
for sg in (1, -1):
    for i, ((a0, y0), (a1, y1)) in enumerate(zip(FRINGE[:-1], FRINGE[1:])): h.sheet([start(0, 0)] + steps(sg * a0, y0), [start(0, -1)] + steps(sg * a1, y1), off=1. - .35 * i + (i % 2) * .8, lapA=0 if i == 0 else 4, closed=True, n=30, over=clear if a1 <= 50 else None)
hair_ = h.mesh(vol.cap(off=-5, back=214, front=122), vol.crown())

# ================================================================ 4. two tops.  The skirt part hangs as cloth, the sleeves are grown from the armholes of the settled cloth
solid = cloth.Volume.solid([body])
def top(T, name, m, wide, sleeves):
    nu, waist = 120, 336; rows_ = np.r_[np.linspace(T[0, 0], 252, 4), np.linspace(256, 292, 10), np.linspace(297, waist, 10), np.linspace(waist + 3.5, T[-1, 0], int((T[-1, 0] - waist) / 3.2))]; G = rings(T, rows_, nu); k = np.clip((rows_ - waist) / (rows_[-1] - waist), 0, 1); arc = arclen(np.vstack([G[-1], G[-1][:1]])); seed = cloth.ripples(arc[:-1], arc[-1], 34, .3, 4)[None] * 2.5 * k[:, None]
    P = cloth.settle(G, seed, wide * k ** .7, closed=True, pin=np.repeat((rows_ <= waist)[:, None], nu, 1), vol=solid, clear=3.5, name=name); fold = cloth.relief(P, G, 8, 3, closed=True)
    me, loop = opening(P, 2, 15, 20, 40, m); other, _ = opening(P, 2, 15, 80, 100, m); both = {tuple(sorted(f)) for f in other.F}; sel = np.array([tuple(sorted(f)) in both for f in me.F]); k = me.V[:, 0] < 0; V_ = np.where(k[:, None], other.V, me.V); me = Mesh(V_, me.F[sel], me.UV[sel], me.M[sel], dict(sc=cloth.tag(fold).reshape(-1, 4), arm=np.zeros((len(me.V), 1))))
    me.M[V.row(me.V[me.F[:, :3]][..., 1]).mean(1) > T[-1, 0] - 9] = mat('Trim')
    if sleeves:
        s, along, _ = sprout(loop, path(SHOULDER, ELBOW, ELBOW * .22 + WRIST * .78), SLEEVE_R, m, n=26, blend=.42); wave = 1.1 * np.sin(along / 5.) * np.exp(-((along - 66) / 20.) ** 2); s.V = s.V + s.vnormals() * wave[:, None]; s.attr('arm', along + 1); s.M[along[s.F[:, :3]].mean(1) > along.max() - 8] = mat('Trim'); s.attr('sc', np.stack([0 * along, 0 * along, .5 * wave, 0 * along], 1)); me = join(me, two(s))
    return shell(me, 1.5, m + 'Lining'), P
tunic, P = top(TUNIC, 'tunic', 'Tunic', .15, True); coat, _ = top(COAT, 'coat', 'Coat', .15, False)
j = int(np.argmin(np.abs(V.row(P[:, 0, 1]) - 332))); n_ = nz(P[j] * [1, 0, 1]); belt = join(band(P[j], n_, 5.5, 2.2, 'Belt', closed=True, off=.3, both=True), place(loft([[(x * 7 * k, y * 7 * k, z) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for k, z in ((1, 0), (1, 2.4), (.75, 3.2))], 'Buckle', None, 'flat').flat(), P[j][0] + [0, 0, 1.4], [0, 0, 1]))
belt = outward(belt)

# ================================================================ 5. a prop: turned parts are a table of (distance, radius)
def turned(table, m): t = np.array(table, float); return tube(np.c_[0 * t[:, 0], 0 * t[:, 0], t[:, 0]], t[:, 1], m, nu=16)
brush = join(turned([(-52, 1.5), (-50, 2.6), (-20, 3.2), (0, 3.4), (30, 2.8), (44, 3.4)], 'Wood'), turned([(43, 4), (44, 4.6), (58, 5.4), (59, 5)], 'Metal'), turned([(58, 4.6), (66, 7), (76, 6.4), (86, 3), (93, .4)], 'Bristle'))
grip = at3(WRIST) + ax * 17 + inward * 11.5 + [0, 0, 6]; brush.V = brush.V + grip; brush = brush.mirror()                               # lies in the palm of the right hand, under the thumb

# ================================================================ 6. paint
# the base is always the brightest colour of a material: textures only darken it, so the shine on the hair would be cut off by a brown base
BASE = dict(Skin='#fbdcc3', Socket='#c98f74', Shirt='#fbf6ea', Shorts='#96a0c2', Eye='#ffffff', Lash='#5a3a2c', Hair='#f6cfa6', HairInner='#7d4a31', Tunic='#70b18d', TunicLining='#4f8a6c', Coat='#f0b95c', CoatLining='#b8792f', Trim=CREAM, Belt='#8f6242', Buckle='#f4d27a', Boot='#8f6242', BootLining='#5b3b27', Wood='#d39a62', Metal='#dfe3ea', Bristle='#6fa8dc')
R_ = lambda D: V.row(D['P'][:, 1])
def dark(h, k): return '#%02x%02x%02x' % tuple(int(255 * v) for v in np.clip(hx(h) * np.array([k, k * .95, k]), 0, 1))
def painter(m, D):
    P, r, b = D['P'], R_(D), BASE[m]; x = np.abs(P[:, 0])
    if m == 'Skin':
        c = ramp(.97 - .75 * D['ao'], '#c9866d', '#eeb698', '#f8cfb3', '#fbdcc3'); front = P[:, 2] > 20; c = mix(c, hx('#f49a86'), .5 * np.exp(-((x - 42) / 11) ** 2 - ((r - 184) / 7) ** 2) * front)
        return mix(c, hx('#a4523f'), front * ss(1.5, .7, np.abs(r - (194.5 - (P[:, 0] / 7.5) ** 2 * 2.6))) * ss(8.5, 7, x))
    if m == 'Eye':
        d = np.hypot((x - EYE[0]) / EYE[2], (r - EYE[1]) / EYE[3]); c = mix(np.broadcast_to(hx('#3b2419'), P.shape), hx('#9a6236'), ss(.45, .75, d) * ss(-6, 12, r - EYE[1])); c = mix(c, hx('#ffffff'), ss(.92, 1., d)); s = np.sign(P[:, 0]); return mix(c, hx('#ffffff'), ss(.30, .22, np.hypot((P[:, 0] - s * EYE[0] + 4) / EYE[2], (r - EYE[1] + 6) / EYE[3])))
    if m == 'Hair': return ramp(hair_tone(D, base=.60, gloss=gloss_band(R_, 104)), '#5f3421', '#8a5136', '#a86a43', '#c08055', '#e2ab7d', '#f6cfa6')
    if m in ('Tunic', 'Coat'):
        return ramp(cloth_tone(D, base=.94, fold=.28), dark(b, .5), dark(b, .68), dark(b, .85), b)
    return ramp(.96 - .7 * D['ao'], dark(b, .5), dark(b, .78), b)
TEX = WORK + '/textures'; PARTS = {}
def bake(n, me, size, occ): paint.bake(n, me, painter, size, BASE, TEX, occ); PARTS[n] = me
bake('Head', head, (1024, 1024), [hair_]); bake('Eyes', balls, (256, 256), []); bake('Body', body, (1024, 1024), []); bake('Hands', hands, (512, 256), []); bake('Feet', feet, (512, 256), []); bake('Hair', hair_, (1024, 1024), [head]); bake('Tunic', tunic, (1024, 1024), []); bake('Belt', belt, (512, 128), []); bake('Coat', coat, (1024, 1024), []); bake('Boots', boots, (512, 512), []); bake('Brush', brush, (256, 256), [])

# ================================================================ 7. one skeleton; body and clothes take their weights from the same function, so they move together
S = rig.Skeleton(); p3 = lambda x, r, z: at3((x, r, z)); S.add('Root', None, [0, 0, 0], [0, 0, 40])
for n, p, r0, r1 in (('Hips', 'Root', 376, 344), ('Spine', 'Hips', 344, 304), ('Chest', 'Spine', 304, 238), ('Neck', 'Chest', 238, 212), ('Head', 'Neck', 212, 60)): S.add(n, p, p3(0, r0, -2), p3(0, r1, -2))
S.both('Shoulder', 'Chest', p3(10, 250, -4), at3(SHOULDER)); S.both('UpperArm', '*Shoulder', at3(SHOULDER), at3(ELBOW)); S.both('LowerArm', '*UpperArm', at3(ELBOW), at3(WRIST)); S.both('Hand', '*LowerArm', at3(WRIST), tip); S.both('UpperLeg', 'Hips', p3(LEG, 386, 0), p3(LEG, 462, 0)); S.both('LowerLeg', '*UpperLeg', p3(LEG, 462, 0), p3(LEG, 556, 0)); S.both('Foot', '*LowerLeg', p3(LEG, 556, 0), p3(LEG, 574, 34))
L1 = np.linalg.norm(at3(ELBOW) - at3(SHOULDER)); L2 = L1 + np.linalg.norm(at3(WRIST) - at3(ELBOW)); from scipy.spatial import cKDTree; SEAM = cKDTree(np.vstack([hole, hole * [-1, 1, 1]]))
PARTS['Hands'].A['arm'] += L2                                                                                      # the hand goes on counting where the arm stops: both sides of the wrist seam get the same weights
def weigh(me):
    w = rig.Weights(S, len(me.V)); r = row(me); s = me.A.get('arm', np.zeros((len(me.V), 1)))[:, 0]; on = s > 0; limb = np.where(on, .5 + .5 * ss(0, 26, s), .5 * ss(20, 0, SEAM.query(me.V)[0]) * ss(238, 256, r)); core = 1 - limb                                                     # half and half on the seam, fading out on both sides of it
    d = me.A.get('leg', np.zeros((len(me.V), 1)))[:, 0]; lg = np.where(d > 0, ss(0, 26, d), 0); core = core * (1 - lg)
    for n, a_ in (('Neck', ss(243, 232, r)), ('Chest', ss(316, 292, r) * ss(232, 243, r)), ('Spine', ss(292, 316, r) * ss(356, 332, r)), ('Hips', ss(332, 356, r))): w.add(n, core * a_)
    for side, q in (('Left', me.V[:, 0] >= 0), ('Right', me.V[:, 0] < 0)):
        e = ss(L1 - 9, L1 + 9, s); v = ss(L2 - 5, L2 + 5, s); w.add(side + 'UpperArm', limb * q * (1 - e)); w.add(side + 'LowerArm', limb * q * e * (1 - v)); w.add(side + 'Hand', limb * q * e * v); k = ss(450, 474, r); w.add(side + 'UpperLeg', lg * q * (1 - k)); w.add(side + 'LowerLeg', lg * q * k)
    return w.done()
def rigid(me, bone): return rig.Weights(S, len(me.V)).add(bone, np.ones(len(me.V))).done()
def shoe_w(me): w = rig.Weights(S, len(me.V)); k = ss(540, 560, row(me)); [w.add(s + b, q * f) for s, q in (('Left', me.V[:, 0] >= 0), ('Right', me.V[:, 0] < 0)) for b, f in (('LowerLeg', 1 - k), ('Foot', k))]; return w.done()
WEIGHT = dict(Head=lambda m: rigid(m, 'Head'), Eyes=lambda m: rigid(m, 'Head'), Hair=lambda m: rigid(m, 'Head'), Feet=shoe_w, Boots=shoe_w, Brush=lambda m: rigid(m, 'RightHand'))

# ================================================================ 8. Blender file, one GLB per wearable, motions
from dollkit.scene import Doll
D = Doll('Person', S, CFG['scale'])
for n, me in PARTS.items(): D.part(n, me, WEIGHT.get(n, weigh)(me), MATLIST, lambda m, n=n: dict(base=BASE[m], tint=f'{TEX}/tint/T_{n}.png', color=f'{TEX}/color/T_{n}.png'))
D.item('Base', 'Body', 'Base', ['Head', 'Eyes', 'Body', 'Hands', 'Feet']); D.item('Bob', 'Bob cut', 'Hair', ['Hair']); D.item('Tunic', 'Tunic with belt', 'Top', ['Tunic', 'Belt']); D.item('Coat', 'Sleeveless coat', 'Top', ['Coat'], worn=False); D.item('Boots', 'Boots', 'Shoes', ['Boots'], hides=['Feet']); D.item('Brush', 'Paint brush', 'RightHand', ['Brush'], worn=False)
wave_ = lambda t, T, k=1: np.sin(2 * np.pi * k * t / T); up = lambda t, a, b, c, d: float(ss(a, b, t) * ss(d, c, t))
def idle(t): q = wave_(t, 4); return dict(Chest=(1.2 * q, 0, 0), Head=(-1. * q, 3 * wave_(t, 4), 0), LeftUpperArm=(0, 0, 1.5 * q), RightUpperArm=(0, 0, -1.5 * q))
def wave(t): k = up(t, 0, .6, 2.2, 2.8); q = np.sin(2 * np.pi * 1.6 * t) * up(t, .5, .8, 2., 2.4); return dict(LeftUpperArm=(0, 0, 88 * k), LeftLowerArm=(0, 0, 40 * k + 14 * q), LeftHand=(0, 0, 12 * q), Head=(0, 8 * k, 5 * k), Chest=(0, 0, -3 * k))
def turn(t): k = up(t, 0, .7, 1.3, 2.); return dict(RightUpperArm=(-35 * k, 0, 0), RightLowerArm=(-55 * k, 0, 0), RightHand=(0, 140 * k, 0))                        # the palm turns over and the forearm stays: what wrists.py looks for
D.clip('idle', 4, idle); D.clip('wave', 2.8, wave); D.clip('turn', 2, turn)
D.export(OUT, TEX, outline=dict(Head='#a5684f', Body='#a5684f', Hands='#a5684f', Feet='#a5684f', Hair='#5f3421', Tunic='#2f5b46', Coat='#8a5a20', Boots='#4a2f20', Belt='#4a2f20', Brush='#6b4a2c', Eyes='#5a3a2c'))
jsave(WORK + '/poses.json', {'arms up': {'LeftUpperArm': [0, 0, 70], 'RightUpperArm': [0, 0, -70]}, 'arms forward': {'LeftUpperArm': [-50, 0, 0], 'RightUpperArm': [-50, 0, 0]}, 'bow': {'Spine': [18, 0, 0], 'Chest': [14, 0, 0]}, 'elbows': {'LeftLowerArm': [-80, 0, 0], 'RightLowerArm': [-80, 0, 0]}}); print('done:', OUT)
