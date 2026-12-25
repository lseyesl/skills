#!/usr/bin/env python3
"""The whole method on a tiny subject: a round snow sprite with a tuft of hair and a cape.
It draws its own turnaround, measures it, models it, paints it, rigs it and exports it.  Read it as the template for a real character.
usage: run.sh example_mascot.py out_folder      (about a minute)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dollkit      # adds the packages
import cv2, numpy as np
from dollkit import cloth, hair, paint, rig, views
from dollkit.eyes import Eye
from dollkit.geom import *
from dollkit.io import imread, imwrite, jsave
from dollkit.paint import cloth_tone, gloss_band, hair_tone, mix, ramp, ss

OUT = sys.argv[1] if len(sys.argv) > 1 else 'mascot_out'; os.makedirs(OUT + '/work', exist_ok=True); WORK = OUT + '/work'

# ---------------------------------------------------------------- 0. a drawing to work from (you get one from the user instead)
ROW = np.array([60, 66, 80, 105, 140, 180, 220, 255, 290, 330, 380, 440, 490, 520, 530.]); WID = np.array([4, 34, 62, 88, 102, 104, 92, 66, 62, 78, 96, 100, 84, 50, 6.]); FRO = np.array([2, 26, 52, 76, 92, 96, 84, 56, 52, 66, 82, 86, 72, 42, 4.]); BAC = -FRO * 1.06
HAIR, CAPE = 9., lambda r: 7 + 14 * (r - 262) / 150           # thickness that lies over the body: read it off the drawing where the layers end
drop = lambda r: 11 * np.clip((130 - r) / 80, 0, 1)            # the hair starts 11 px above the scalp
def draw():
    im = np.full((600, 1500, 3), 255, np.uint8); at_ = lambda q, r: pch(ROW, q, np.clip(r, 60, 530)); body, hair_c, cape_c = (250, 244, 238), (246, 222, 196), (236, 150, 130)
    def fill(r, L, R, c): cv2.fillPoly(im, [np.r_[np.c_[L, r], np.c_[R, r][::-1]].round().astype(np.int32)], c, cv2.LINE_AA)
    r = np.linspace(60, 530, 300)
    for x, L, R in ((220, WID, WID), (620, FRO, -BAC), (1020, WID, WID)): fill(r, x - at_(L, r), x + at_(R, r), body)
    r = np.linspace(262, 412, 100); g = CAPE(r); w, f, k = at_(WID, r), at_(FRO, r), -at_(BAC, r); fill(r, 220 - w - g, 220 - w * .62, cape_c); fill(r, 220 + w * .62, 220 + w + g, cape_c); fill(r, 620 - f * .72, 620 + k + g, cape_c); fill(r, 1020 - w - g, 1020 + w + g, cape_c)
    r = np.linspace(50, 224, 120); w, f, k = [at_(q, r + drop(r)) + HAIR for q in (WID, FRO, -BAC)]; inner = np.where(r < 112, 0, w * np.clip((r - 112) / 90, 0, 1) ** .5); fill(r, 220 - w, 220 - inner, hair_c); fill(r, 220 + inner, 220 + w, hair_c); fill(r, 620 - np.where(r < 112, f, f * np.clip(1 - (r - 112) / 60, -.8, 1)), 620 + k, hair_c); fill(r, 1020 - w, 1020 + w, hair_c)
    for x in (180, 260): cv2.ellipse(im, (x, 176), (12, 15), 0, 0, 360, (120, 70, 50), -1, cv2.LINE_AA)
    cv2.ellipse(im, (536, 176), (5, 15), 0, 0, 360, (120, 70, 50), -1, cv2.LINE_AA); imwrite(WORK + '/turnaround.png', im)
draw(); CFG = dict(image='turnaround.png', ground=560, scale=.0016, dist=None, eye=300, side_faces='left', views=dict(front=dict(cx=220, yaw=0, box=[90, 20, 350, 570]), side=dict(cx=620, yaw=90, box=[490, 20, 750, 570]), back=dict(cx=1020, yaw=180, box=[890, 20, 1150, 570]))); jsave(WORK + '/views.json', CFG); V = views.Views.load(WORK + '/views.json')

# ---------------------------------------------------------------- 1. measure the outline, then peel off what lies over the body
img = imread(WORK + '/turnaround.png')[..., ::-1]; M = views.figure_mask(img, 3); R0 = np.arange(51, 529.); fr = views.extents(M, 60, 380, R0); si = views.extents(M, 460, 780, R0); out_w = lambda r: np.interp(r, R0, (fr[:, 1] - fr[:, 0]) / 2); out_f = lambda r: np.interp(r, R0, 620 - si[:, 0]); out_b = lambda r: np.interp(r, R0, 620 - si[:, 1])       # the side view faces left: z = cx - px
rows = np.linspace(61, 528, 70); up = np.where(rows < 226, rows - drop(rows), rows); over = np.where(rows < 226, HAIR, np.where((rows > 260) & (rows < 414), CAPE(rows), 0)); half = out_w(up) - over; back = out_b(up) + over; front = out_f(up) - np.where(rows < 120, HAIR, 0)
smooth = lambda q: np.convolve(np.pad(q, 2, 'edge'), [.1, .2, .4, .2, .1], 'valid'); half, front, back = smooth(half), smooth(front), smooth(back)

# ---------------------------------------------------------------- 2. body: one closed surface through the measured sections, with real eye sockets
th = 2 * np.pi * np.arange(72) / 72; th = th - .3 * np.sin(th); sec = lambda y: [np.interp(y, rows, q) for q in (half, front, back)]
def ring(y): w, f, b = sec(y); return np.stack([w * np.sin(th), np.full(72, float(V.Y(y))), np.where(np.cos(th) > 0, f, -b) * np.cos(th)], 1)
grid_ = np.array([ring(y) for y in rows]); px = np.stack([V.cx + grid_[..., 0], V.row(grid_[..., 1])], -1)
def surf(p): p = np.asarray(p, float); x = p[:, 0] - V.cx; w, f, _ = sec(p[:, 1]); return np.stack([x, V.Y(p[:, 1]), f * np.sqrt(np.clip(1 - (x / w) ** 2, .01, None))], 1)
t = np.linspace(0, 2 * np.pi, 36, endpoint=False); eye = Eye(np.stack([260 + 12 * np.cos(t), 176 + 15 * np.sin(t)], 1), surf, rim=2., dome=3.6); skin, wall = eye.cut(grid_, px, 'Snow'); eyes = eye.ball(gaze=(260, 176)); lid = lambda k: fan(grid_[k], grid_[k].mean(0) + [0, 2. if k == 0 else -2., 0], 'Snow', flip=(k != 0)); body = weld(join(skin, lid(0), lid(-1))); body = join(body, wall)

# ---------------------------------------------------------------- 3. hair: volume from the silhouettes (+ thickness), sheets from the top layer down, then loose locks
hy = np.linspace(50, 250, 18); low = hy > 222; HV = np.c_[hy, np.where(low, np.interp(hy, rows, half) + HAIR, out_w(hy)), np.where(low, np.interp(hy, rows, front), out_f(np.minimum(hy, 118))), np.where(low, np.interp(hy, rows, back) - HAIR, out_b(hy))]; HV[:, 2] = np.where(hy < 118, HV[:, 2], np.interp(hy, rows, front) + HAIR)
vol = hair.HairVolume(HV, V, zs=-2, nf=2, nb=2); h = hair.Hair(vol)
start = lambda x, z: [x, float(V.Y(50.5)), z]; down = lambda deg, y1, k=7: [vol.onshell(np.array([np.sin(np.radians(deg)) * 60, float(V.Y(y)), np.cos(np.radians(deg)) * 60]))[0] for y in np.linspace(62, y1, k)]
EDGE = [(14, 112), (44, 130), (80, 178), (118, 214), (150, 222), (184, 224)]                                                               # angle round the head, lowest row: read these off the drawing
h.sheet([start(-3, 0)] + down(-17, 84), [start(3, 0)] + down(17, 84), off=.4, closed=True, n=20)                                            # lies under the parting, so that no gap shows at the crown
for sg in (1, -1):
    for i, ((a0, y0), (a1, y1)) in enumerate(zip(EDGE[:-1], EDGE[1:])): h.sheet([start(-sg * 1, 0)] + down(sg * a0, y0), [start(-sg * 1, -2)] + down(sg * a1, y1), off=1.5 - .5 * i, lapA=0 if i == 0 else 4, closed=True, n=30)
    h.edges([[sg * 22, V.Y(74), vol.z_at(22, 74, 2)], [sg * 40, V.Y(110), vol.z_at(40, 110, 3)], [sg * 58, V.Y(150), vol.z_at(58, 150, 3)], [sg * 66, V.Y(186), vol.z_at(66, 186, 1)]], [[sg * 40, V.Y(78), vol.z_at(40, 78, 2)], [sg * 62, V.Y(112), vol.z_at(62, 112, 3)], [sg * 76, V.Y(150), vol.z_at(76, 150, 3)], [sg * 66, V.Y(186), vol.z_at(66, 186, 1)]], lift=1.5)
hair_ = h.mesh(vol.cap(off=-5, back=200, front=104), vol.crown())

# ---------------------------------------------------------------- 4. cape: the wanted shape first, then let it hang as cloth cut 14 % too wide
nv, nu = 46, 150; A = np.linspace(38, 322, nu); T = np.array([[(lambda w, f, b, k: [np.sin(np.radians(a)) * (w + 5 + 14 * k), float(V.Y(262 + 150 * k)), (f if np.cos(np.radians(a)) > 0 else -b) * np.cos(np.radians(a)) + (5 + 14 * k) * np.cos(np.radians(a))])(*[float(np.interp(262 + 150 * k, rows, q)) for q in (half, front, back)], k) for a in A] for k in np.linspace(0, 1, nv)])
arc = np.cumsum(np.r_[0, np.linalg.norm(np.diff(T[-1], axis=0), axis=1)]); wide = .14 * np.linspace(0, 1, nv) ** .7; seed = cloth.ripples(arc, arc[-1], 30, .3, 5, closed=False)[None] * 3 * np.linspace(0, 1, nv)[:, None]; pin = np.zeros((nv, nu), bool); pin[0] = True; box = cloth.Volume.solid([body])
P = cloth.settle(T, seed, wide, pin=pin, vol=box, clear=3., name='cape'); fold = cloth.relief(P, T, 9, 3); cape, _, _ = sheet(P, 'Cape', 1.6, lining='CapeLining', attrs=dict(sc=cloth.tag(fold)))
n0 = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0)); out_ = P * [1, 0, 1]
if (n0 * out_).sum() < 0: cape, _, _ = sheet(P, 'Cape', 1.6, lining='CapeLining', attrs=dict(sc=cloth.tag(fold)), flip=True)

# ---------------------------------------------------------------- 5. paint: palettes come from the drawing, dark to light
BASE = dict(Socket='#c3cdea', Eye='#ffffff', Snow='#fdfcff', Hair='#cfe6ff', HairInner='#9fc0e6', Cape='#7f8ff0', CapeLining='#5a5fb8'); row = lambda D: V.row(D['P'][:, 1])
def painter(m, D):
    if m == 'Snow': return ramp(.95 - .7 * D['ao'] - .12 * ss(420, 540, row(D)), '#a9b4d8', '#d3dbf2', '#f1f4fd', '#fdfcff')
    if m == 'Hair': return ramp(hair_tone(D, base=.60, gloss=gloss_band(row, 112)), '#5c7fb4', '#86a9d8', '#a9cbf0', '#c4defa', '#e4f2ff', '#ffffff')
    if m == 'Socket': return ramp(1 - D['ao'], '#7f8cb8', '#c3cdea')
    if m == 'Eye': d = np.hypot((np.abs(D['P'][:, 0]) - 40) / 12, (D['P'][:, 1] - V.Y(176)) / 15); c = mix(np.broadcast_to(paint.hx('#324678'), D['P'].shape), paint.hx('#5f86d8'), ss(.55, .75, d) * ss(150, 192, row(D))); return mix(c, paint.hx('#ffffff'), ss(.24, .18, np.hypot((np.abs(D['P'][:, 0]) - 36) / 12, (D['P'][:, 1] - V.Y(169)) / 15)))
    if m == 'HairInner': return np.broadcast_to(paint.hx('#9fc0e6'), D['P'].shape)
    if m == 'Cape': return ramp(cloth_tone(D), '#2f3b9a', '#4a58c4', '#6473de', '#7f8ff0')
    return ramp(.8 - .5 * D['ao'], '#2f3282', '#474b9f', '#5a5fb8')
TEX = WORK + '/textures'
for n, me, size, occ in (('Body', body, (512, 512), [hair_, cape]), ('Eyes', eyes, (256, 128), []), ('Hair', hair_, (1024, 1024), [body]), ('Cape', cape, (1024, 512), [body])): paint.bake(n, me, painter, size, BASE, TEX, occ)

# ---------------------------------------------------------------- 6. skeleton and weights
P3 = lambda x, py, z: [x, float(V.Y(py)), z]; S = rig.Skeleton(); S.add('Root', None, [0, 0, 0], [0, 0, 40]); S.add('Hips', 'Root', P3(0, 500, 0), P3(0, 400, 0)); S.add('Chest', 'Hips', P3(0, 400, 0), P3(0, 262, 0)); S.add('Head', 'Chest', P3(0, 262, 0), P3(0, 70, 0)); S.chain('Cape', 'Chest', [P3(0, 270, -62), P3(0, 330, -84), P3(0, 412, -104)])
y = lambda me: V.row(me.V[:, 1])
def body_w(me): w = rig.Weights(S, len(me.V)); r = y(me); hd = 1 - ss(250, 276, r); hp = ss(380, 430, r); return w.add('Head', hd).add('Hips', hp * (1 - hd)).add('Chest', (1 - hp) * (1 - hd)).done()
def cape_w(me): w = rig.Weights(S, len(me.V)); r = y(me); k = ss(272, 310, r) * ss(40, -40, me.V[:, 2]); return w.add('Chest', 1 - k).chain('Cape', r, [270, 335, 412], 18, k).done()

# ---------------------------------------------------------------- 7. Blender file, GLB per wearable, FBX, manifest
from dollkit.scene import Doll
D = Doll('Mascot', S, CFG['scale']); look = lambda n: (lambda m: dict(base=BASE[m], tint=f'{TEX}/tint/T_{n}.png', color=f'{TEX}/color/T_{n}.png'))
D.part('Body', body, body_w(body), MATLIST, look('Body')); D.part('Eyes', eyes, rig.Weights(S, len(eyes.V)).add('Head', np.ones(len(eyes.V))).done(), MATLIST, look('Eyes')); D.part('Hair', hair_, rig.Weights(S, len(hair_.V)).add('Head', np.ones(len(hair_.V))).done(), MATLIST, look('Hair')); D.part('Cape', cape, cape_w(cape), MATLIST, look('Cape'))
D.item('Base', 'Body', 'Base', ['Body', 'Eyes']); D.item('Hair', 'Hair', 'Hair', ['Hair']); D.item('Cape', 'Cape', 'Cape', ['Cape']); D.export(OUT, TEX, outline=dict(Body='#7d86ad', Hair='#4a6a9c', Cape='#262c6e')); jsave(WORK + '/poses.json', {'nod': {'Head': [20, 0, 0]}, 'bow': {'Chest': [18, 0, 0], 'Head': [10, 0, 0]}}); print('done:', OUT)
