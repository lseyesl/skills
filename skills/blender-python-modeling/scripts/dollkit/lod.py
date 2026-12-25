#!/usr/bin/env python3
"""Lighter copies of the finished model for middle and far distance.
usage: run.sh lod.py model.blend out_folder [--levels mid=0.4,far=0.15] [--set Hair=0.6,Eyes=1] [--drop Lining,Inner] [--floor 120]
--set    a part's own share, used instead of the level's number when it is larger (hair below about a half gets ragged edges)
--drop   leave out faces whose material has one of these words in its name, in every level: linings end up on the outside when few triangles are left
--floor  no part gets fewer triangles than this
Same bones, names and uv as the original, so the files can be swapped.  Broken normals are repaired on the way (darkfaces.py).
Then look at every level in motion:   run.sh turntable.py out/x_far.glb far.jpg --at wave:0.8 --style colour,holes"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dollkit
import bpy
import darkfaces
from dollkit.scene import export_glb

def share(text): return {k: float(v) for k, v in (q.split('=') for q in text.split(',') if q)}
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('blend'); p.add_argument('out'); p.add_argument('--levels', default='mid=0.4,far=0.15'); p.add_argument('--set', default=''); p.add_argument('--drop', default=''); p.add_argument('--floor', type=int, default=120); a = p.parse_args(); own = share(a.set); drop = [q.lower() for q in a.drop.split(',') if q]; os.makedirs(a.out, exist_ok=True)
    for level, ratio in share(a.levels).items():
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend)); arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); objs = [o for o in bpy.data.objects if o.type == 'MESH' and o.parent == arm and not o.hide_render]; total = [0, 0]
        for o in objs:
            m = o.data
            for q in [q for q in o.modifiers if q.type == 'SOLIDIFY']: o.modifiers.remove(q)
            tri = lambda: sum(q.loop_total - 2 for q in m.polygons); was = tri(); total[0] += was
            if drop:
                import bmesh; b = bmesh.new(); b.from_mesh(m); gone = [i for i, s in enumerate(m.materials) if s and any(d in s.name.lower() for d in drop)]; bmesh.ops.delete(b, geom=[f for f in b.faces if f.material_index in gone], context='FACES'); b.to_mesh(m); b.free()
            now = tri(); r = min(1., max(ratio, own.get(o.name, 0), a.floor / max(now, 1)))
            if r < 1:
                g = o.vertex_groups.new(name='_border'); touch = {}                                       # where two materials meet nothing may move, or trims and hems turn into teeth
                for q in m.polygons:
                    for v in q.vertices: touch.setdefault(v, set()).add(q.material_index)
                border = [v for v, k in touch.items() if len(k) > 1]; g.add(border, 1., 'REPLACE') if border else None
                d = o.modifiers.new('less', 'DECIMATE'); d.ratio = r; d.use_collapse_triangulate = True; d.vertex_group = '_border'; d.invert_vertex_group = True; d.vertex_group_factor = 4.             # 'invert' is what makes the group protect
                with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]): bpy.ops.object.modifier_move_to_index(modifier='less', index=0); bpy.ops.object.modifier_apply(modifier='less')
                o.vertex_groups.remove(o.vertex_groups['_border'])
            total[1] += tri(); print(f'{level:6s} {o.name:16s} {was:7d} -> {tri():6d} triangles')
        f = os.path.join(a.out, f'{os.path.splitext(os.path.basename(a.blend))[0]}_{level}.glb'); export_glb(f, arm, objs, moving=bool(arm.animation_data)); print(f'{level:6s} together        {total[0]:7d} -> {total[1]:6d}'); darkfaces.look(f, fix=True)
if __name__ == '__main__': main()
