"""Ajian dense JSON -> metre/Z-up features + local FK channels. Host Python only."""
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation

ENGINE = Path(__file__).resolve().parents[1] / 'vendor/ajian-motion'
sys.path.insert(0, str(ENGINE))
from movement import rig
from movement.format import resample, valid_time

# Source X right, Y up, Z forward. Blender X right, -Y forward, Z up.
C = np.array([[1., 0, 0], [0, 0, -1], [0, 1, 0]])
LEFT = np.array([-1., 0, 0])
FWD = np.array([0., -1, 0])
BASIS = np.column_stack((LEFT, FWD, [0., 0, 1]))


def validate(track):
    sec = valid_time(track['duration'])
    if 'grid' in track:
        raise ValueError('Use --input to reconstruct sparse cards first')
    n = len(track['poses'])
    if n < 9:
        raise ValueError('Need at least nine samples for motion checks')
    x = resample(track['poses'], np.linspace(0, 1, n))
    for key, prop in track.get('props', {}).items():
        a = np.asarray(prop['xyz_xyzw'], dtype=float)
        if (a.ndim != 2 or not len(a) or a.shape[1] != 7 or not np.isfinite(a).all()
                or np.max(abs(np.linalg.norm(a[:, 3:], axis=1) - 1)) > .005):
            raise ValueError('Invalid prop trajectory: ' + key)
    return sec, x


def features(track):
    sec, x = validate(track)
    n = len(x)
    p, d = rig.unpack(x[:, :3], x[:, 3:])
    pos = {k: v @ C.T for k, v in p.items()}
    rest = rig.T @ C.T
    local = Rotation.from_quat(x[:, 3:].reshape(-1, 4)).as_matrix()
    local = Rotation.from_matrix(C @ local @ C.T).as_quat().reshape(n, 51, 4)
    signs = np.where((local[1:] * local[:-1]).sum(2) < 0, -1, 1)
    local[1:] *= signs.cumprod(0)[..., None]
    cols = {'hips': pos[1], 'local_xyzw': local}
    base = {'hips': rest[1].tolist()}
    for name, k in [('hips', 1), ('chest', 3), ('head', 5)]:
        world = C @ d[k] @ C.T
        cols[('pelvis' if name == 'hips' else name) + '_q'] = Rotation.from_matrix(world).as_quat()[:, [3, 0, 1, 2]]
        # Blender mathutils ZXY is extrinsic, returned in x,y,z order.
        rot = Rotation.from_matrix(BASIS.T @ world @ BASIS)
        cols[name + '_rot'] = rot.as_euler('zxy', degrees=True)[:, [1, 2, 0]]
    def pitch(v):
        return np.degrees(np.arctan2(-v[..., 2], np.linalg.norm(v[..., :2], axis=-1)))
    for side, foot, arm in [('l', 71, 7), ('r', 85, 33)]:
        for key, j in [('ank_', foot), ('ball_', foot + 1)]:
            cols[key + side] = pos[j]
            base[key + side] = rest[j].tolist()
        cols['tip_' + side] = pos[foot+1] + (d[foot+1] @ [0, 0, .06]) @ C.T
        cols['fpitch_' + side] = pitch(pos[foot+1]-pos[foot]) - pitch(rest[foot+1]-rest[foot])
        ua, fa = [rig.unit(pos[j+1] - pos[j]) for j in (arm, arm+1)]
        cols['ua_' + side], cols['fa_' + side] = ua, fa
        cols['arm_' + side] = np.degrees(np.arctan2(ua @ FWD, -ua[:, 2]))
        cols['elbow_' + side] = np.degrees(np.arccos(np.clip((ua*fa).sum(1), -1, 1)))
    return dict(schema='ajian-fk-1', fps=(n-1)/sec, duration=sec, frames=[1, n],
                leg=float(np.linalg.norm(rest[69]-rest[71])), rest=base,
                forward=FWD.tolist(), left=LEFT.tolist(), names=[rig.labels[i] for i in rig.ids],
                parents=[rig.labels.get(rig.par[i]) for i in rig.ids],
                data=[dict(f=i+1, **{k: v[i].tolist() for k, v in cols.items()}) for i in range(n)])
