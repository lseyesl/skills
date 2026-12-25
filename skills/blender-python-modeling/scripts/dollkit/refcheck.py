#!/usr/bin/env python3
"""Checks the drawing before you model: do its views agree with each other?
usage: run.sh refcheck.py views.json
heights:   every view should start and end on the same rows
halves:    how much wider the character's left half is than the right one, seen from the front and the back (generated drawings are often lopsided)
opposite:  the outline of a view must be the mirror image of the view from the other side.  Where it is not, no model can match both:
           the best average overlap for such a pair is printed, so you know when to stop"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dollkit
import numpy as np
from dollkit.io import imread, jload
from dollkit.views import figure_mask

def main():
    if len(sys.argv) != 2 or sys.argv[1] in ('-h', '--help'): sys.exit(__doc__)
    cfg = jload(sys.argv[1]); img = cfg['image'] if os.path.isabs(cfg['image']) else os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), cfg['image']); M = figure_mask(imread(img)[..., ::-1]); C = {}
    for n, v in cfg['views'].items():
        x0, y0, x1, y1 = v['box']; m = M[y0:y1, x0:x1]; r = np.where(m.any(1))[0]; W = 2 * max(v['cx'] - x0, x1 - v['cx']); W = int(W) + 8; c = np.zeros((M.shape[0], 2 * (W // 2) + 1), bool); s = round(W // 2 - v['cx']); xs = np.arange(x0, x1) + s; ok = (xs >= 0) & (xs < c.shape[1]); c[y0:y1, xs[ok]] = m[:, ok]; C[n] = c                       # centred on the body axis
        half = lambda q: np.where(q.any(1), q.shape[1] - q[:, ::-1].argmax(1), 0)[r + y0]; mid = c.shape[1] // 2; R, L = half(c[:, mid:]), half(c[:, :mid + 1][:, ::-1]); note = ''
        if v['yaw'] % 180 == 0: left, right = (R, L) if v['yaw'] % 360 == 0 else (L, R); note = f"   her left half is {100 * (left.sum() / max(right.sum(), 1) - 1):+.1f} % wider than the right one"
        print(f"{n:10s} yaw {v['yaw']:6.1f}   rows {r[0] + y0} to {r[-1] + y0}, height {r[-1] - r[0] + 1}{note}")
    done = set()
    for n, v in cfg['views'].items():
        for k, w in cfg['views'].items():
            if n < k and abs((v['yaw'] - w['yaw']) % 360 - 180) < 1 and (n, k) not in done:
                done.add((n, k)); a, b = C[n], C[k][:, ::-1]; w_ = max(a.shape[1], b.shape[1]); pad = lambda q: np.pad(q, ((0, 0), ((w_ - q.shape[1]) // 2,) * 2)); a, b = pad(a), pad(b); best = max((((a & q).sum() / (a | q).sum()), s) for s in range(-12, 13) for q in [np.roll(b, s, 1)])
                print(f'{n} against mirrored {k}: overlap {best[0]:.3f}' + (f' (after moving it {best[1]:+d} px: check cx)' if abs(best[1]) > 2 else '') + f'   -> no model can average more than about {(1 + best[0]) / 2:.3f} on these two')
if __name__ == '__main__': main()
