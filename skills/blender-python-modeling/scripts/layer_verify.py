"""Optional Blender second pass. Verify local overlaps independently of pixel masks."""
import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0,str(Path(__file__).resolve().parent))
from layer_worker import extract


def subset_tree(v,f):
    idx,rev = np.unique(f,return_inverse=True)
    return BVHTree.FromPolygons(v[idx].tolist(),rev.reshape(-1,3).tolist(),all_triangles=True)


def verify(config,report):
    items = []
    for check in report['checks'].values():
        if check['status']!='review' or not check.get('sample'):
            continue
        ev = check['sample']
        vert,faces,idx,mats = extract(config,ev['frame'])
        a,b = ev['outer_hit'],ev['inner_hit']
        # Local box encloses both hits, plus 2% of stature in every direction.
        p,q = np.array(a['point']),np.array(b['point'])
        radius = .02*np.ptp(vert[:,2])
        pts = vert[faces]
        nearby = ((pts.min(axis=1)<=np.maximum(p,q)+radius)&
                  (pts.max(axis=1)>=np.minimum(p,q)-radius)).all(axis=1)
        groups = np.array([m[3] for m in mats])[idx]
        out = np.flatnonzero(nearby&(groups==1))
        inn = np.flatnonzero(nearby&(groups==2))
        if not len(out) or not len(inn):
            raise ValueError('Mapped geometry absent near sampled ray')
        outer,inner = subset_tree(vert,faces[out]),subset_tree(vert,faces[inn])
        direction = (p-q)/np.linalg.norm(p-q)
        origin = q-direction*radius
        distances = [tree.ray_cast(origin,direction)[3] for tree in (outer,inner)]
        pairs = outer.overlap(inner)
        items.append(dict(issue_id=check['issue_id'],frame=ev['frame'],
                          local_ray_distances=distances,overlap_candidates=len(pairs),
                          pairs=[[mats[idx[out[i]]][0],mats[idx[inn[j]]][0]]
                                 for i,j in pairs[:5]]))
    return items


if __name__=='__main__':
    cfg,src,dest = map(Path,sys.argv[sys.argv.index('--')+1:])
    report = json.loads(src.read_text())
    for path,k in [(cfg,'config'),(Path(bpy.data.filepath),'blend')]:
        with path.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=report[k]:
                raise ValueError('Stale layer report')
    dest.write_text(json.dumps(verify(json.loads(cfg.read_text()),report),indent=1))
