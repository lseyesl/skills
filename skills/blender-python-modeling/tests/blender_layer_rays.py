"""Run in Blender background with --python-exit-code 1 and a C compiler."""
import ctypes
import sys
import tempfile
import subprocess
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

scripts = Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(scripts))
from layer_worker import sample

with tempfile.TemporaryDirectory() as tmp:
    binary = str(Path(tmp)/'kernel.so')
    subprocess.run(['cc','-shared','-O3','-fPIC',str(scripts/'layer_rays.c'),'-o',binary,'-lm'],check=True)
    lib = ctypes.CDLL(binary)
    lib.cast.restype = None
    gen = np.random.default_rng(246)
    points = gen.uniform(-10,75,(120,3)).astype('f')
    faces = np.arange(120,dtype='i').reshape(-1,3)
    groups = np.arange(40,dtype='B')%3
    depth,hit,normal = sample(lib,points,faces,groups,64)
    for k in range(3):
        tris = faces if k==0 else faces[groups==k]
        tree = BVHTree.FromPolygons(points.tolist(),tris.tolist(),all_triangles=True)
        for y in range(64):
            for x in range(64):
                p,n,i,_ = tree.ray_cast((x+.5,y+.5,-20),(0,0,1))
                if i is None:
                    assert hit[k,y,x]==-1
                else:
                    assert abs(depth[k,y,x]-p.z)<.001
                    if k==0:
                        assert np.dot(normal[y,x],n)>.999
    print('RAYS_OK 12288 comparisons')
