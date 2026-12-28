"""Blender subprocess. Extract evaluated surfaces and sample orthographic rays."""
import ctypes as ct
import colorsys
import json
import re
import sys
from pathlib import Path

import bpy
import numpy as np


def color(mat):
    if mat is None:
        return [.6]*3
    rgb = mat.diffuse_color[:3]
    if mat.use_nodes and mat.node_tree:
        shader = next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
        if shader:
            rgb = shader.inputs['Base Color'].default_value[:3]
    return np.clip(rgb,0,1)**(1/2.2)


def extract(config,frame):
    bpy.context.scene.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    verts,faces,materials,indices = [],[],[],[]
    base = 0
    for obj in bpy.context.scene.objects:
        if obj.hide_render or obj.type not in {'MESH','CURVE','SURFACE','FONT'}:
            continue
        ev = obj.evaluated_get(graph)
        mesh = ev.to_mesh()
        try:
            mesh.calc_loop_triangles()
            n = len(mesh.loop_triangles)
            if not n:
                continue
            xyz = np.empty(len(mesh.vertices)*3,'f')
            mesh.vertices.foreach_get('co',xyz)
            mat = np.asarray(ev.matrix_world,'f')
            verts.append(xyz.reshape(-1,3)@mat[:3,:3].T+mat[:3,3])
            ids = np.empty(n,'i')
            tr = np.empty(n*3,'i')
            mesh.loop_triangles.foreach_get('vertices',tr)
            mesh.loop_triangles.foreach_get('material_index',ids)
            faces.append(tr.reshape(-1,3)+base)
            base += len(mesh.vertices)
            slots = [s.material for s in ev.material_slots] or [None]
            indices.append(ids.clip(0,len(slots)-1)+len(materials))
            for s in slots:
                name = s.name if s else ''
                rgb = color(s)
                g = 0
                for j,label in enumerate(('outer','inner'),1):
                    rule = config[label]
                    expr = rule.get('pattern')
                    hue,sat,val = colorsys.rgb_to_hsv(*rgb)
                    if any(l<=hue*360<=r and sat>=s and val>=t for l,r,s,t in rule.get("hsv",[])):
                        g = j
                        break
                    if expr and re.search(expr,obj.name+'/'+name,re.I):
                        g = j
                        break
                    if any(all(a<=b<=c for a,b,c in zip(low,rgb,high))
                           for low,high in rule.get('colors',[])):
                        g = j
                        break
                materials.append([obj.name,name,list(map(float,rgb)),g])
        finally:
            ev.to_mesh_clear()
    return np.concatenate(verts),np.concatenate(faces),np.concatenate(indices),materials


def sample(lib,v,f,group,h):
    depth = np.full((3,h,h),np.inf,'f')
    hits = np.full(depth.shape,-1,'i')
    normal = np.zeros((h,h,3),'f')
    arrays = [np.ascontiguousarray(v,'f'),np.ascontiguousarray(f,'i'),
              np.ascontiguousarray(group,'B'),depth,hits,normal]
    if (arrays[0].ndim!=2 or arrays[0].shape[1]!=3 or not np.isfinite(arrays[0]).all()
        or f.shape!=(len(group),3) or f.min()<0 or f.max()>=len(v) or group.max()>2):
        raise ValueError('Invalid ray input')
    lib.cast(h,h,len(f),*[ct.c_void_p(a.ctypes.data) for a in arrays])
    return depth,hits,normal


def run(spec,out,library):
    lib = ct.CDLL(str(library))
    lib.cast.restype = None
    h = int(spec.get('resolution',256))
    if not 64<=h<=1024:
        raise ValueError('Use resolution 64–1024')
    frames = spec['frames']
    if not frames or len(set(frames))!=len(frames):
        raise ValueError('Use distinct frames, rest first')
    manifest = {}
    for frame in frames:
        v,f,idx,mats = extract(spec,frame)
        if frame==frames[0]:
            lo,hi = v.min(0),v.max(0)
            center = (lo+hi)/2
            scale = float(hi[2]-lo[2])
            if scale<=0:
                raise ValueError('No measurable height')
        group = np.array([x[3] for x in mats],'B')[idx]
        if not np.any(group==1) or not np.any(group==2):
            raise ValueError('Missing outer or inner geometry, check selectors')
        for view,angle in spec['views'].items():
            if not re.fullmatch('[a-zA-Z0-9_-]+',view):
                raise ValueError('Invalid view name')
            a = np.deg2rad(angle)
            rot = np.array([[np.cos(a),0,-np.sin(a)],[np.sin(a),0,np.cos(a)],[0,-1,0]],'f')
            u = (v-center)@rot*h/scale
            u[:,:2] += h/2
            depth,hit,norm = sample(lib,u,f,group,h)
            key = f'{view}_{frame}'
            ids = np.where(hit>=0,idx[hit],-1)
            np.savez(out/(key+'.npz'),depth=depth,ids=ids,normal=norm,face=hit)
            manifest[key] = dict(center=center.tolist(),scale=scale,rot=rot.tolist(),
                                 materials=mats,triangles=len(f))
    (out/'rays.json').write_text(json.dumps(manifest))


if __name__=='__main__':
    config,dest,library = map(Path,sys.argv[sys.argv.index('--')+1:])
    run(json.loads(config.read_text()),dest,library)
