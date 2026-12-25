#!/usr/bin/env python3
"""Checks the motions inside a GLB: do they join, does anything jump, do the feet slide, does every moving bone move something?
usage: run.sh motions.py model.glb [--fps 30] [--loops idle,walk] [--home idle] [--feet LeftFoot,RightFoot] [--jump 25] [--join 0.5]
loops:   first and last frame must be equal (names with idle, loop, walk, run or talk in them count by themselves)
others:  start and end must equal the first frame of --home, otherwise the switch shows as a hop
jump:    largest turn of one bone within a single frame, degrees.  A big one is usually an angle that ran past 180 and flipped"""
import argparse, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dollkit
import numpy as np
from dollkit.glb import Glb

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('file'); p.add_argument('--loops'); p.add_argument('--home', help='reference clip (defaults to idle when present)'); p.add_argument('--feet', help='comma-separated names, without namespace'); p.add_argument('--jump', type=float, default=25.); p.add_argument('--join', type=float, default=.5)
    p.add_argument('--fps', type=float, default=30., help='sample rate of the exported action')
    a = p.parse_args()
    if not np.isfinite(a.fps) or not 0 < a.fps <= 1000:
        p.error('Expected fps in (0, 1000]')
    FPS = a.fps
    g = Glb(a.file); skins = g.j.get('skins') or sys.exit('no skeleton in this file'); J = sorted({i for s in skins for i in s['joints']}); C = {q.get('name', str(i)): q for i, q in enumerate(g.anims)}; bad = []
    if not C: sys.exit('no motion in this file')
    if a.loops and set(a.loops.split(',')) - set(C):
        p.error('Named loop missing from export')
    if a.home and a.home not in C:
        p.error('Named home clip missing from export')
    if a.feet and set(a.feet.split(',')) - {g.names[i].split(':')[-1] for i in J}:
        p.error('Named foot missing from skeleton')
    if not all(np.isfinite(x) and x >= 0 for x in (a.join, a.jump)):
        p.error('Expected non-negative finite motion limits')
    a.home = a.home or 'idle'
    a.feet = a.feet or 'LeftFoot,RightFoot'
    loops = a.loops.split(',') if a.loops else [n for n in C if re.search('idle|loop|walk|run|talk', n, re.I)]; home = a.home if a.home in C else None; W = {}; L = {}
    for n, q in C.items(): t = np.append(np.arange(0, g.seconds(q) - 1e-6, 1 / FPS), g.seconds(q)); L[n] = g.track(q, t); W[n] = np.stack(g.world(L[n]))                    # node, time, 4, 4
    H = np.stack(g.world([[x[None] for x in r] for r in g.rest]))[:, 0]; height = np.ptp(H[J, 1, 3]) or 1.; mm = lambda d: d / height * 100                      # distances in % of the skeleton's height: works for any unit
    def differ(A, B):
        size = lambda M: np.linalg.norm(M[:, :3, 0], axis=1); ok = (size(A) > 1e-3) | (size(B) > 1e-3); K = np.array(J)[ok[J]]                                     # bones scaled to nothing are hidden props
        d = np.linalg.norm(A[K, :3, 3] - B[K, :3, 3], axis=1); R = lambda M: M[K, :3, :3] / np.maximum(size(M)[K], 1e-9)[:, None, None]; c = np.degrees(np.arccos(np.clip((np.einsum('nij,nij->n', R(A), R(B)) - 1) / 2, -1, 1)))
        i, k = int(c.argmax()), int(d.argmax()); return float(c[i]), float(mm(d[k])), f'{c[i]:.2f} deg ({g.names[K[i]]}), {mm(d[k]):.2f} % ({g.names[K[k]]})'
    feet = [i for i in J if g.names[i].split(':')[-1] in a.feet.split(',')]
    if not feet:
        print('Foot travel not observed: no matching feet')
    for n in C:
        M = W[n]; said = [f'{n:12s} {g.seconds(C[n]):5.2f} s']
        pairs = [('first/last', M[:, 0], M[:, -1])] if n in loops else [(f'start/{home}', W[home][:, 0], M[:, 0]), (f'end/{home}', W[home][:, 0], M[:, -1])] if home else []
        if not pairs:
            bad.append(f'{n}: no transition reference, specify --home or --loops')
        for label, A, B in pairs:
            deg, far, text = differ(A, B); said.append(f'{label} {text}')
            if deg > a.join or far > a.join: bad.append(f'{n}: {label} does not join, {text}')
        best = (0, '', 0)
        for i in J:
            q = L[n][i][1]; step = np.degrees(2 * np.arccos(np.clip(np.abs((q[1:] * q[:-1]).sum(1)), 0, 1)))
            if len(step) and step.max() > best[0]: best = (step.max(), g.names[i], step.argmax() / FPS)
        said.append(f'fastest bone {best[0]:.1f} deg/frame ({best[1]} at {best[2]:.2f} s)')
        if best[0] > a.jump: bad.append(f'{n}: {best[1]} turns {best[0]:.0f} deg within one frame at {best[2]:.2f} s')
        if feet: F = M[feet][:, :, :3, 3]; said.append(f'feet move {mm(np.ptp(F[..., [0, 2]], axis=1).max()):.2f} %, lift {mm(np.ptp(F[..., 1], axis=1).max()):.2f} %')
        print('  |  '.join(said))
    use = np.zeros(len(g.nodes))
    for q, _, p_ in g.primitives():
        if 'skin' in q and 'JOINTS_0' in p_['attributes']: j = np.array(g.j['skins'][q['skin']]['joints']); np.add.at(use, j[g.get(p_['attributes']['JOINTS_0'], raw=True).astype(int)], g.get(p_['attributes']['WEIGHTS_0']))
    if use.any():
        for i in reversed(g.order):
            if i in g.parent: use[g.parent[i]] += use[i]
        lazy = []
        for i in J:
            turn = max(float(np.degrees(2 * np.arccos(np.clip(np.abs(L[n][i][1] @ L[n][i][1][0]), 0, 1))).max()) for n in C)
            if use[i] < 1e-6 and turn > 2: lazy.append(f'{g.names[i]} ({turn:.0f} deg)')
        if lazy: bad.append('bones that turn but hold no point (forgotten weights?): ' + ', '.join(lazy))
    print('\n'.join(['problems:'] + bad) if bad else 'all motions join'); sys.exit(bool(bad))
if __name__ == '__main__': main()
