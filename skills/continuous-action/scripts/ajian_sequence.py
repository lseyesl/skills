"""Compose dense body tracks with explicit timing, yaw and overlap. No implicit prop release."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from ajian_features import validate
from movement.format import read, resample, rows


def join(spec, folder):
    fps = spec.get('fps', 60)
    if type(fps) is not int or not 1 <= fps <= 240 or not spec['clips']:
        raise ValueError('Need clips and integer fps 1..240')
    merged, events, available = None, [], 0
    for item in spec['clips']:
        track = read(folder/item['file'])
        seconds, _ = validate(track)
        if track.get('props') or track.get('kitchen'):
            raise ValueError('Use the complete prop track and author ownership in Blender')
        n = round(seconds*fps)+1
        count = item.get('overlap', 0)
        if n < 2 or type(count) is not int or not 0 <= count < n or count > available:
            raise ValueError('Invalid overlap in samples')
        x = resample(track['poses'], np.linspace(0,1,n))
        turn = Rotation.from_euler('y', float(item.get('yaw', 0)), degrees=True)
        x[:, :3] = turn.apply(x[:, :3])
        x[:, 3:7] = (turn * Rotation.from_quat(x[:, 3:7])).as_quat()
        start = 0
        if merged is not None:
            if count < 2:
                raise ValueError('Provide at least two overlapping samples')
            start = len(merged)-count
            # Align at the declared body transition. Contacts need their own target constraints.
            x[:, [0,2]] += merged[start,[0,2]] - x[0,[0,2]]
            for i, u in enumerate(np.linspace(0,1,count)):
                w = u*u*(3-2*u)
                x[i,:3] = (1-w)*merged[start+i,:3] + w*x[i,:3]
                q = merged[start+i,3:].reshape(-1,4)
                dest = x[i,3:].reshape(-1,4)
                r = Rotation.from_quat(q)
                delta = (r.inv()*Rotation.from_quat(dest)).as_rotvec()
                dest[:] = (r*Rotation.from_rotvec(delta*w)).as_quat()
            merged = np.concatenate((merged[:start],x))
        else:
            merged = x
        available = n-count
        events.append(dict(file=item['file'], start=start/fps, end=(len(merged)-1)/fps,
                           overlap_samples=count, yaw=item.get('yaw',0)))
    sec = (len(merged)-1)/fps
    if not .1 <= sec <= 30:
        raise ValueError('Split into 0.1..30 second takes')
    return dict(duration=sec, poses=rows(resample(merged,np.linspace(0,1,len(merged)))),
                controller='sequence', segments=events)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('plan',type=Path)
    p.add_argument('output',type=Path)
    args = p.parse_args()
    result = join(read(args.plan), args.plan.parent)
    with args.output.open('x') as f:
        json.dump(result,f,allow_nan=False)
