"""Reopen and render native GNM candidates in an isolated Blender CLI process."""
import bpy
import json
import math
from mathutils import Vector
import numpy as np
from pathlib import Path
import sys


def axes(values):
    return values[:, [0, 2, 1]] * np.array([1, -1, 1], 'f')


def read_array(collection, name, width, dtype='f'):
    values = np.empty(len(collection) * width, dtype)
    collection.foreach_get(name, values)
    return values.reshape(-1, width)


def aim(obj, position):
    obj.location = position
    obj.rotation_euler = (Vector((0, -.025, .275)) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def build(data, path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    mesh = bpy.data.meshes.new('GNM')
    mesh.from_pydata(axes(data['vertices']).tolist(), [], data['quads'].tolist())
    mesh.update()
    obj = bpy.data.objects.new('Head', mesh)
    scene.collection.objects.link(obj)
    mesh.uv_layers.new(name='GNM_UDIM').data.foreach_set('uv', data['uv'].astype('f').ravel())
    obj.shape_key_add(name='Basis')
    obj.shape_key_add(name='Pose', from_mix=False).data.foreach_set('co', axes(data['posed']).ravel())
    mat = bpy.data.materials.new('Ivory')
    mat.diffuse_color = (.91, .76, .61, 1)
    mat.roughness = .92
    mesh.materials.append(mat)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 6
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 512
    scene.render.resolution_percentage = 100
    scene.world = bpy.data.worlds.new('Slate')
    scene.world.color = (.23, .28, .36)
    for loc, power in [((-.36, -.5, .78), 8), ((.43, -.45, .32), 3), ((.3, .52, .62), 7)]:
        bpy.ops.object.light_add(type='AREA')
        light = bpy.context.object
        light.data.energy = power
        light.data.size = .35
        aim(light, loc)
    bpy.ops.object.camera_add()
    cam = scene.camera = bpy.context.object
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = .33
    aim(cam, (0, -1.025, .275))
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            area.spaces.active.region_3d.view_perspective = 'CAMERA'
    bpy.ops.wm.save_as_mainfile(filepath=str(path))


def verify(data, path):
    bpy.ops.wm.open_mainfile(filepath=str(path))
    scene = bpy.context.scene
    obj = bpy.data.objects['Head']
    mesh = obj.data
    loops = read_array(mesh.loops, 'vertex_index', 1, 'i')
    uv = read_array(mesh.uv_layers.active.data, 'uv', 2)
    checks = dict(vertices=len(mesh.vertices), quads=len(mesh.polygons),
                  faces=all(p.loop_total == 4 for p in mesh.polygons)
                  and np.array_equal(loops.ravel(), data['quads'].ravel()),
                  uv_error=float(np.max(abs(uv - data['uv'].reshape(-1, 2)))))
    for name, value in [('vertices', 0.), ('posed', 1.)]:
        mesh.shape_keys.key_blocks['Pose'].value = value
        bpy.context.view_layer.update()
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        evaluated.calc_loop_triangles()
        checks[name + '_zero'] = sum(t.area == 0 for t in evaluated.loop_triangles)
        points = read_array(evaluated.vertices, 'co', 3)
        checks[name + '_error'] = float(np.max(abs(points - axes(data[name]))))
        for deg in ([0] if value else [0, 45, 90]):
            a = math.radians(deg)
            aim(scene.camera, (-math.sin(a), -.025 - math.cos(a), .275))
            scene.render.filepath = str(path.with_name(path.stem + ('-pose' if value else str(deg)) + '.png'))
            bpy.ops.render.render(write_still=True)
    checks['pose_max_delta'] = float(np.max(abs(data['vertices'] - data['posed'])))
    path.with_suffix('.json').write_text(json.dumps(checks, indent=2))
    if not checks['faces'] or any(v > 1e-6 for k, v in checks.items() if k.endswith(('_error', '_zero'))):
        raise ValueError(f'GNM round trip failed: {checks}')


if __name__ == '__main__':
    if not bpy.app.background or '--factory-startup' not in sys.argv[:sys.argv.index('--')]:
        raise RuntimeError('Use an isolated background process with --factory-startup')
    folder, out = (Path(arg).resolve() for arg in sys.argv[sys.argv.index('--') + 1:])
    out.mkdir(parents=True, exist_ok=False)
    for label in 'ABCD':
        if label == 'D' and not (folder / 'D.npz').exists():
            continue
        with np.load(folder / (label + '.npz')) as data:
            dest = out / (label + '.blend')
            build(data, dest)
            verify(data, dest)
