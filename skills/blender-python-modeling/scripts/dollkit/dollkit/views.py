"""turn pixels of the front / side / back drawings into 3D points, and measure the drawing"""
import numpy as np
from .io import jload

class Views:
    """front_cx, side_cz, back_cx: image column of the body axis in each view.  ground: image row of the floor.
    dist: camera distance in pixels (None = orthographic).  eye: image row the camera looks at.
    side_faces: 'left' when the character looks to the left in the side view (then we see her left side)."""
    def __init__(s, front_cx, side_cz, back_cx, ground, dist=None, eye=0., side_faces='left', quarter_cx=None, quarter_yaw=30.):
        s.cx, s.cz, s.cb, s.g, s.d, s.eye = float(front_cx), float(side_cz), float(back_cx), float(ground), dist, float(eye)
        s.sf = 1. if side_faces == 'left' else -1.; s.cq = quarter_cx; s.yaw = quarter_yaw
    @staticmethod
    def load(path):
        """the same json file compare.py reads"""
        c = jload(path); v = c['views']
        return Views(v['front']['cx'], v['side']['cx'], v['back']['cx'], c['ground'], c.get('dist'), c.get('eye', 0), c.get('side_faces', 'left'), v.get('quarter', {}).get('cx'), v.get('quarter', {}).get('yaw', 30.))
    def Y(s, py): return s.g - np.asarray(py, float)              # image row -> height
    def row(s, y): return s.g - np.asarray(y, float)              # height -> image row
    def q(s, depth):
        """shrink factor for something `depth` px nearer to the camera than the body axis"""
        return 1. if s.d is None else 1. - np.asarray(depth, float) / s.d
    def _r(s, py, q): return s.eye + (np.asarray(py, float) - s.eye) * q
    # one view plus a known depth
    def front(s, px, py, z=0.): q = s.q(z); return np.array([(px - s.cx) * q, s.Y(s._r(py, q)), z])
    def back(s, px, py, z=0.): q = s.q(-z); return np.array([(s.cb - px) * q, s.Y(s._r(py, q)), z])
    def side(s, px, py, x=0.): q = s.q(s.sf * x); return np.array([x, s.Y(s._r(py, q)), s.sf * (s.cz - px) * q])
    # two views at the same height: x from the front (or back), z from the side
    def fs(s, dx, side_px, py):
        """dx = distance from the middle in the front view (+ = character's left)"""
        x, z = float(dx), s.sf * (s.cz - side_px)
        for _ in range(4): x, z = dx * s.q(z), s.sf * (s.cz - side_px) * s.q(s.sf * x)
        return np.array([x, s.Y(s._r(py, (s.q(z) + s.q(s.sf * x)) / 2)), z])
    def bs(s, dx, side_px, py):
        x, z = float(dx), s.sf * (s.cz - side_px)
        for _ in range(4): x, z = dx * s.q(-z), s.sf * (s.cz - side_px) * s.q(s.sf * x)
        return np.array([x, s.Y(s._r(py, (s.q(-z) + s.q(s.sf * x)) / 2)), z])

def figure_mask(img, tol=14):
    """True where the picture differs from its (plain) background; img = RGB uint8"""
    a = np.asarray(img)[..., :3].astype(int); bg = np.median(np.concatenate([a[:6].reshape(-1, 3), a[-6:].reshape(-1, 3), a[:, :6].reshape(-1, 3), a[:, -6:].reshape(-1, 3)]), 0)
    return np.abs(a - bg).max(-1) > tol

def extents(mask, x0, x1, rows):
    """leftmost and rightmost figure pixel between columns x0..x1 on every row (nan where empty): the silhouette table"""
    out = []
    for r in rows:
        k = np.where(mask[int(round(r)), int(x0):int(x1)])[0]; out.append((np.nan, np.nan) if len(k) == 0 else (x0 + k[0], x0 + k[-1] + 1))
    return np.array(out, float)
