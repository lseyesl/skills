"""parts -> Blender scene -> .blend, one GLB per wearable, dressed GLB, FBX, textures and manifest.json"""
import math, os, shutil
import bpy, numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector
from .geom import nz
from .io import jsave
from .paint import hx, s2l

def lin(h): c = s2l(hx(h)); return (float(c[0]), float(c[1]), float(c[2]), 1.)

def export_glb(path, arm, objs, moving=False):
    """selected parts plus the whole skeleton; options this Blender version does not know are left out"""
    for o in bpy.context.view_layer.objects: o.select_set(False)
    for o in (arm, *objs): o.hide_viewport = False; o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = arm; p = dict(export_format='GLB', use_selection=True, export_skins=True, export_yup=True, export_animations=moving, export_animation_mode='NLA_TRACKS', export_force_sampling=True, export_extras=True, export_influence_nb=4, export_def_bones=False, export_rest_position_armature=True); known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys(); bpy.ops.export_scene.gltf(filepath=path, **{k: v for k, v in p.items() if k in known})

def key_light(yaw=0.):
    """the light turns with the view, as in the drawing"""
    for l in [x for x in bpy.data.objects if x.type == 'LIGHT' and x.data.type == 'SUN']: l.rotation_euler = (Matrix.Rotation(math.radians(yaw), 3, 'Z') @ Vector((.42, .95, -.72))).to_track_quat('-Z', 'Y').to_euler()

def stage():
    """white surroundings and one soft sun"""
    sc = bpy.context.scene; ids = [e.identifier for e in sc.render.bl_rna.properties['engine'].enum_items]; sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in ids else 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in ids else 'CYCLES'; sc.view_settings.view_transform = 'Standard'
    w = bpy.data.worlds.new('World'); sc.world = w
    if w.node_tree is None: w.use_nodes = True
    bg = next((n for n in w.node_tree.nodes if n.type == 'BACKGROUND'), None)
    if bg is None: bg = w.node_tree.nodes.new('ShaderNodeBackground'); o = w.node_tree.nodes.new('ShaderNodeOutputWorld'); w.node_tree.links.new(bg.outputs[0], o.inputs[0])
    bg.inputs[0].default_value = (1, 1, 1, 1); bg.inputs[1].default_value = .9; l = bpy.data.lights.new('Key', 'SUN'); l.energy = 1.; sc.collection.objects.link(bpy.data.objects.new('Key', l)); key_light()

class Doll:
    """scale: metres per drawing pixel"""
    def __init__(s, name, skel, scale=.00125):
        bpy.ops.wm.read_factory_settings(use_empty=True); s.name, s.skel, s.k = name, skel, scale; s.objs = {}; s.items = []; s.info = {}; s.mats = {}; s.final = {}; s.arm = s._armature()
    def _b(s, p): p = np.asarray(p, float); return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1) * s.k      # drawing axes -> Blender axes (z up, facing -y)
    def _armature(s):
        a = bpy.data.armatures.new(s.name + 'Rig'); o = bpy.data.objects.new(s.name + 'Rig', a); bpy.context.scene.collection.objects.link(o); bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='EDIT'); E = {}
        for n, p, h, t, kind in s.skel.bones:
            b = a.edit_bones.new(n); b.head = s._b(h); b.tail = s._b(t); b.parent = E[p] if p else None; b.align_roll(Vector((0, -1, 0)) if abs((b.tail - b.head).normalized().y) < .9 else Vector((0, 0, 1))); E[n] = b
            if p and (E[p].tail - b.head).length < 1e-6: b.use_connect = True
        bpy.ops.object.mode_set(mode='OBJECT'); a.display_type = 'STICK'; return o
    def material(s, name, base, tint=None, color=None, alpha=False, rough=.9):
        if name in s.mats: return s.mats[name]
        m = bpy.data.materials.new(name)
        if m.node_tree is None: m.use_nodes = True
        nt = m.node_tree; bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'); bs.inputs['Roughness'].default_value = rough; bs.inputs['Specular IOR Level'].default_value = .2; m.diffuse_color = lin(base); m.use_backface_culling = not alpha
        if tint:
            t = nt.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(os.path.abspath(tint), check_existing=True); t.location = (-700, 200)
            if alpha: nt.links.new(t.outputs['Color'], bs.inputs['Base Color']); nt.links.new(t.outputs['Alpha'], bs.inputs['Alpha'])
            else: x = nt.nodes.new('ShaderNodeMix'); x.data_type = 'RGBA'; x.blend_type = 'MULTIPLY'; x.inputs['Factor'].default_value = 1.; x.location = (-320, 200); x.label = 'recolour: change B'; c = [i for i in x.inputs if i.type == 'RGBA']; c[1].default_value = lin(base); nt.links.new(t.outputs['Color'], c[0]); nt.links.new(next(o for o in x.outputs if o.type == 'RGBA'), bs.inputs['Base Color'])
        else: bs.inputs['Base Color'].default_value = lin(base)
        if color: s.final[name] = os.path.abspath(color); m['color_texture'] = os.path.basename(color)      # no path of this computer ends up in the files
        m['base_color'] = base; s.mats[name] = m; return m
    def part(s, name, me, weights, matlist, material):
        """me: Mesh, weights: points x bones, matlist: geom.MATLIST, material(material name) -> dict(base=, tint=, color=, alpha=, rough=)"""
        q = me.F[:, 3] >= 0; m = bpy.data.meshes.new(name); lt = np.where(q, 4, 3); ls = np.concatenate([[0], np.cumsum(lt)[:-1]]); k = me.F >= 0; li = me.F[k]
        m.vertices.add(len(me.V)); m.vertices.foreach_set('co', s._b(me.V).ravel()); m.loops.add(len(li)); m.loops.foreach_set('vertex_index', li.astype(np.int32)); m.polygons.add(len(me.F)); m.polygons.foreach_set('loop_start', ls.astype(np.int32)); ids = np.unique(me.M)
        for i in ids: d = material(matlist[i]); m.materials.append(s.material(d.get('name', f'{name}_{matlist[i]}'), d['base'], d.get('tint'), d.get('color'), d.get('alpha', False), d.get('rough', .9)))
        m.update(calc_edges=True); m.polygons.foreach_set('material_index', np.searchsorted(ids, me.M).astype(np.int32)); m.polygons.foreach_set('use_smooth', me.S); m.uv_layers.new(name='UVMap').data.foreach_set('uv', me.UV[k].astype(np.float32).ravel()); m.validate(clean_customdata=False)
        c = bpy.data.collections.new(name); bpy.context.scene.collection.children.link(c); o = bpy.data.objects.new(name, m); c.objects.link(o)
        for b in np.where(weights.max(0) > 0)[0]:
            g = o.vertex_groups.new(name=s.skel.bones[b][0]); w = np.round(weights[:, b], 3)
            for v in np.unique(w):
                if v > 0: g.add(np.where(w == v)[0].tolist(), float(v), 'REPLACE')
        o.parent = s.arm; o.modifiers.new('Armature', 'ARMATURE').object = s.arm; s.objs[name] = o; return o
    def item(s, id, label, slot, objects, hides=(), worn=True):
        """one entry of the wardrobe.  hides: objects switched off while it is worn (hands under gloves, feet under boots ...).
        worn=False: a spare, exported on its own but left out of the dressed file and hidden in the .blend"""
        s.items.append(dict(id=id, label=label, slot=slot, objects=list(objects), hidesWhenWorn=list(hides), wornByDefault=bool(worn)))
        for n in objects: s.objs[n]['slot'] = slot; s.objs[n]['label'] = label
    def clip(s, name, seconds, pose, fps=30):
        """bake a motion.  pose(t) -> {bone: (x, y, z) degrees round the bone's own axes, or a Quaternion}.  Ends up in the dressed GLB"""
        a = bpy.data.actions.new(name); a.use_fake_user = True; ad = s.arm.animation_data or s.arm.animation_data_create(); ad.action = a; bpy.context.scene.render.fps = fps; last = {}
        for b in s.arm.pose.bones: b.rotation_mode = 'QUATERNION'
        for f in range(round(seconds * fps) + 1):
            P = pose(f / fps)
            for b in s.arm.pose.bones:
                if b.name not in P and b.name not in last: continue
                r = P.get(b.name, (0, 0, 0)); q = r if isinstance(r, Quaternion) else Euler([math.radians(v) for v in r]).to_quaternion()
                if b.name in last and q.dot(last[b.name]) < 0: q.negate()
                last[b.name] = q; b.rotation_quaternion = q; b.keyframe_insert('rotation_quaternion', frame=f)
        t = ad.nla_tracks.new(); t.name = name; t.strips.new(name, 0, a).name = name; t.mute = True; ad.action = None
        for b in s.arm.pose.bones: b.rotation_quaternion = (1, 0, 0, 0)
    def _glb(s, path, objs, moving=False): export_glb(path, s.arm, objs, moving)
    def _final_colour(s, on):
        """FBX knows no multiply step, so swap in the textures that already carry the final colour"""
        for m in s.mats.values():
            nt = m.node_tree; t = next((n for n in nt.nodes if n.type == 'TEX_IMAGE'), None); x = next((n for n in nt.nodes if n.type == 'MIX'), None); bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
            if not (t and x and m.get('color_texture')): continue
            if on: m['_tint'] = t.image.name; t.image = bpy.data.images.load(s.final[m.name], check_existing=True); nt.links.new(t.outputs['Color'], bs.inputs['Base Color'])
            else: t.image = bpy.data.images[m['_tint']]; del m['_tint']; nt.links.new(next(o for o in x.outputs if o.type == 'RGBA'), bs.inputs['Base Color'])
    def outline(s, colours, default='#6a5a66', width=1.):
        """ink line as a Solidify modifier: easy to switch off per part.  colours: {object name: '#rrggbb'}.  Only the camera sees the shell, so it casts no shade"""
        for n, o in s.objs.items():
            m = bpy.data.materials.new('Outline_' + n); m.use_backface_culling = True
            if m.node_tree is None: m.use_nodes = True
            nt = m.node_tree; nt.nodes.clear(); out = nt.nodes.new('ShaderNodeOutputMaterial'); e = nt.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value = lin(colours.get(n, default)); t = nt.nodes.new('ShaderNodeBsdfTransparent'); g = nt.nodes.new('ShaderNodeNewGeometry'); x = nt.nodes.new('ShaderNodeMixShader'); r = nt.nodes.new('ShaderNodeLightPath'); inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.; hi = nt.nodes.new('ShaderNodeMath'); hi.operation = 'MAXIMUM'; nt.links.new(r.outputs['Is Camera Ray'], inv.inputs[1]); nt.links.new(g.outputs['Backfacing'], hi.inputs[0]); nt.links.new(inv.outputs[0], hi.inputs[1]); nt.links.new(hi.outputs[0], x.inputs[0]); nt.links.new(e.outputs[0], x.inputs[1]); nt.links.new(t.outputs[0], x.inputs[2]); nt.links.new(x.outputs[0], out.inputs[0])
            o.data.materials.append(m); d = o.modifiers.new('Outline', 'SOLIDIFY'); d.thickness = s.k * width; d.offset = 1.; d.use_flip_normals = True; d.use_rim = False; d.material_offset = len(o.data.materials)
    def export(s, out, textures=None, outline=None, extra=None):
        """textures: the folder bake() wrote.  outline: {object: colour} or None"""
        out = os.path.abspath(out); os.makedirs(out + '/parts', exist_ok=True); hidden = {h for i in s.items if i['wornByDefault'] for h in i['hidesWhenWorn']} | {n for i in s.items if not i['wornByDefault'] for n in i['objects']}; s._glb(f'{out}/{s.name}_dressed.glb', [o for n, o in s.objs.items() if n not in hidden], moving=bool(s.arm.animation_data))
        for i in s.items: s._glb(f"{out}/parts/{i['id']}.glb", [s.objs[n] for n in i['objects']])
        s._final_colour(True); bpy.ops.object.select_all(action='DESELECT'); [o.select_set(True) for o in (s.arm, *s.objs.values())]; bpy.context.view_layer.objects.active = s.arm
        bpy.ops.export_scene.fbx(filepath=f'{out}/{s.name}_all_parts.fbx', use_selection=True, object_types={'ARMATURE', 'MESH'}, use_mesh_modifiers=False, add_leaf_bones=False, bake_anim=False, path_mode='COPY', embed_textures=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='-Z', axis_up='Y'); s._final_colour(False)
        if textures: shutil.copytree(textures, out + '/textures', dirs_exist_ok=True)
        tri = lambda o: sum(p.loop_total - 2 for p in o.data.polygons); J = dict(name=s.name, units='meter', axes=dict(glb='+Y up, +Z forward', blend='+Z up, -Y forward'), items=[dict(i, file=f"parts/{i['id']}.glb", triangles=sum(tri(s.objs[n]) for n in i['objects']), materials=[dict(name=m.name, object=n, baseColor=m.get('base_color'), textures={k: f'textures/{k}/T_{n}' + ('_gray' if k == 'gray' else '') + '.png' for k in ('tint', 'color', 'gray')} if m.get('color_texture') else {}) for n in i['objects'] for m in s.objs[n].data.materials]) for i in s.items],
            skeleton=dict(root=s.arm.name, count=len(s.skel.bones), bones=[dict(name=n, parent=p, kind=k) for n, p, h, t, k in s.skel.bones], swayChains=s.skel.sway_chains()), files=dict(editable=f'{s.name}.blend', dressed=f'{s.name}_dressed.glb', fbx=f'{s.name}_all_parts.fbx'), **(extra or {})); jsave(out + '/manifest.json', J)
        for n in hidden: s.objs[n].hide_viewport = s.objs[n].hide_render = True
        if outline is not None: s.outline(outline)
        stage(); bpy.context.scene.frame_set(0); bpy.ops.file.pack_all(); [setattr(i, 'filepath_raw', '//textures/' + os.path.basename(os.path.dirname(i.filepath)) + '/' + os.path.basename(i.filepath)) for i in bpy.data.images if i.packed_file]; bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(f'{out}/{s.name}.blend'), compress=True); return J
