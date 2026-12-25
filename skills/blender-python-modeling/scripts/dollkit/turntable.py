#!/usr/bin/env python3
"""Pictures of the model from all round: the way to find what the drawing's own views do not show.
usage: run.sh turntable.py model.blend|model.glb out.jpg [options]
--preset around     eight sides at eye level (default)
         sweep      eight sides at eye level, from above and from below
         chin       front, both 30 degrees, both sides, from below, from above
--angles "0:0,45:20,180:-30"     your own list, yaw:pitch (pitch > 0 looks down)
--style colour,clay,holes        one row each.  clay shows the shape without the paint; holes paints every inside face magenta: magenta where cloth or skin should be = a hole or a flipped face
--mark Lining       in the clay row, paint materials with this word in their name magenta: is the lining showing outside?
--focus Head        fill the picture with what this bone carries          --zoom 1.3
--only A,B  --hide A  --show A   objects       --at wave:0.8   a moment of a motion
--each              one picture per entry of manifest.json instead (--angles gives the side)
--size 360  --columns 8  --samples 12 (more = less grain, slower)"""
import argparse, math, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dollkit      # adds the packages
import bpy, cv2, numpy as np
from mathutils import Matrix, Vector
from dollkit.io import imread, imwrite, jload
from dollkit.scene import key_light, stage

PRESET = dict(around=[(y, 0) for y in range(0, 360, 45)], sweep=[(y, p) for p in (0, 35, -30) for y in range(0, 360, 45)], chin=[(0, 0), (30, 0), (-30, 0), (90, 0), (-90, 0), (0, -25), (0, 25)])

def load(path, samples):
    if path.lower().endswith('.glb'): bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=os.path.abspath(path)); stage()
    else: bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path))
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'; c = sc.cycles; c.device = 'CPU'; c.samples = samples; c.use_denoising = False; c.max_bounces = 2; c.transparent_max_bounces = 12; sc.view_settings.view_transform = 'Standard'; sc.render.film_transparent = True
def meshes(): return [o for o in bpy.data.objects if o.type == 'MESH' and o.users_scene and not (o.name.startswith('Icosphere') and not o.vertex_groups)]      # the glTF importer leaves a bone-shape helper behind
def visible(o, on): o.hide_render = o.hide_viewport = not on; o.hide_set(not on)
def pose(what):
    name, t = what.rsplit(':', 1); act = next((a for a in bpy.data.actions if a.name == name), None) or next((a for a in bpy.data.actions if a.name.startswith(name)), None)
    if act is None: raise SystemExit(f'no motion {name}; there are: ' + ', '.join(a.name for a in bpy.data.actions))
    for o in bpy.data.objects:
        if o.type == 'ARMATURE':
            ad = o.animation_data or o.animation_data_create()
            for n in ad.nla_tracks: n.mute = True
            ad.action = act
            if getattr(act, 'slots', None) and ad.action_slot is None: ad.action_slot = act.slots[0]
    f = float(t) * bpy.context.scene.render.fps / bpy.context.scene.render.fps_base; bpy.context.scene.frame_set(int(f), subframe=f % 1)
def bounds(objs, bone=None):
    """points of the visible objects (or only what a bone and its children carry), posed"""
    dg = bpy.context.evaluated_depsgraph_get(); out = []; names = None
    if bone:
        b = next((a.bones[bone] for a in bpy.data.armatures if bone in a.bones), None) or sys.exit(f'no bone called {bone}'); names = {bone} | {c.name for c in b.children_recursive}
    for o in objs:
        off = [m for m in o.modifiers if m.type == 'SOLIDIFY' and m.show_viewport]; [setattr(m, 'show_viewport', False) for m in off]; dg.update(); e = o.evaluated_get(dg); m = e.to_mesh(); V = np.array([e.matrix_world @ v.co for v in m.vertices]).reshape(-1, 3)
        if names: g = {v.index for v in o.vertex_groups if v.name in names}; V = V[[sum(q.weight for q in v.groups if q.group in g) > .5 for v in m.vertices]]
        out.append(V); e.to_mesh_clear(); [setattr(m, 'show_viewport', True) for m in off]
    V = np.concatenate(out); return V if len(V) else sys.exit('nothing to look at')
def paint(name, colour, back=None, glow=False):
    m = bpy.data.materials.new(name); m.use_backface_culling = False
    if m.node_tree is None: m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); out = nt.nodes.new('ShaderNodeOutputMaterial'); a = nt.nodes.new('ShaderNodeEmission' if glow else 'ShaderNodeBsdfDiffuse'); a.inputs[0].default_value = (*colour, 1)
    if back is None: nt.links.new(a.outputs[0], out.inputs[0]); return m
    b = nt.nodes.new('ShaderNodeEmission'); b.inputs[0].default_value = (*back, 1); g = nt.nodes.new('ShaderNodeNewGeometry'); x = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(g.outputs['Backfacing'], x.inputs[0]); nt.links.new(a.outputs[0], x.inputs[1]); nt.links.new(b.outputs[0], x.inputs[2]); nt.links.new(x.outputs[0], out.inputs[0]); return m
def style(kind, mark):
    if kind == 'colour': return
    clay, pink = paint('clay', (.55, .55, .55), (1, 0, .6) if kind == 'holes' else None), paint('pink', (1, 0, .6), glow=True)
    for o in meshes():
        for m in [m for m in o.modifiers if m.type == 'SOLIDIFY']: o.modifiers.remove(m)
        if not o.data.materials: o.data.materials.append(clay)
        for i, m in enumerate(o.data.materials): o.data.materials[i] = pink if mark and m and mark.lower() in m.name.lower() and kind != 'holes' else clay
def shoot(V, yaw, pitch, size, zoom, tmp, centre=None, span=None):
    a, b = math.radians(yaw), math.radians(pitch); right = Vector((math.cos(a), math.sin(a), 0)); back = Vector((math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b))); up = back.cross(right); sc = bpy.context.scene; c = bpy.data.cameras.new('t'); o = bpy.data.objects.new('t', c); sc.collection.objects.link(o)
    mid = Vector((V.max(0) + V.min(0)) / 2) if centre is None else centre; far = float(np.linalg.norm(np.ptp(V, axis=0))); span = span or far; c.type = 'ORTHO'; c.ortho_scale = span / zoom; c.clip_end = far * 20 + 10; o.matrix_world = Matrix((right, up, back)).transposed().to_4x4(); o.matrix_world.translation = mid + back * (far * 4 + 1); sc.camera = o; sc.render.resolution_x = sc.render.resolution_y = size; sc.render.resolution_percentage = 100; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'; f = os.path.join(tmp, 'v.png'); sc.render.filepath = f; key_light(yaw)
    bpy.ops.render.render(write_still=True); bpy.data.objects.remove(o); r = imread(f, cv2.IMREAD_UNCHANGED); al = r[..., 3:] / 255.; return (r[..., :3] * al + 250 * (1 - al)).astype(np.uint8).copy()
def label(im, text): cv2.putText(im, text, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, .5, (120, 90, 60), 1, cv2.LINE_AA); return im
def sheet(tiles, columns): tiles = tiles + [np.full_like(tiles[0], 250)] * (-len(tiles) % columns); return np.vstack([np.hstack(tiles[i:i + columns]) for i in range(0, len(tiles), columns)])

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('model'); p.add_argument('out')
    for k, d in dict(preset='around', angles=None, style='colour', mark=None, focus=None, only='', hide='', show='', at=None).items(): p.add_argument('--' + k, default=d)
    p.add_argument('--zoom', type=float, default=1.); p.add_argument('--size', type=int, default=360); p.add_argument('--columns', type=int, default=0); p.add_argument('--samples', type=int, default=12); p.add_argument('--each', action='store_true'); v = sys.argv[1:]
    if '--angles' in v[:-1]: i = v.index('--angles'); v[i:i + 2] = ['--angles=' + v[i + 1]]                     # or a list that starts with a minus would be taken for an option
    a = p.parse_args(v); load(a.model, a.samples); views = [tuple(float(v) for v in q.split(':')) for q in a.angles.split(',')] if a.angles else PRESET[a.preset]; pick = lambda s: [q for q in s.split(',') if q]
    for q in pick(a.only) + pick(a.hide) + pick(a.show):
        if q not in bpy.data.objects: raise SystemExit(f'no object {q}; there are: ' + ', '.join(o.name for o in meshes()))
    for o in meshes(): visible(o, o.name in pick(a.only) if a.only else (not o.hide_render or o.name in pick(a.show)) and o.name not in pick(a.hide))
    if a.at: pose(a.at)
    tmp = tempfile.mkdtemp(); rows = []
    try:
        if a.each:
            items = jload(os.path.join(os.path.dirname(os.path.abspath(a.model)), 'manifest.json'))['items']; y, t = views[0] if a.angles else (25., 8.)
            for i in items:
                for o in meshes(): visible(o, o.name in i['objects'])
                V = bounds([o for o in meshes() if not o.hide_render]); rows.append(label(shoot(V, y, t, a.size, a.zoom, tmp), i['id']))
            imwrite(a.out, sheet(rows, a.columns or min(len(rows), 6)))
        else:
            seen = [o for o in meshes() if not o.hide_render]; V = bounds(seen, a.focus); size = np.ptp(V, axis=0); span = float(max(np.hypot(size[0], size[1]), size[2])) * 1.08; mid = Vector((V.max(0) + V.min(0)) / 2)
            for k in a.style.split(','):
                style(k, a.mark); rows += [label(shoot(V, y, t, a.size, a.zoom, tmp, mid, span), f'{k} {y:g} / {t:g}') for y, t in views]
            imwrite(a.out, sheet(rows, a.columns or min(len(views), 8)))
    finally: shutil.rmtree(tmp, ignore_errors=True)
    print('wrote', a.out)
if __name__ == '__main__': main()
