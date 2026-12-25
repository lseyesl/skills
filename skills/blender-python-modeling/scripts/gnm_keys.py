"""Blender CLI import of gnm_batch.py output. No runtime Python dependency."""
from pathlib import Path
import sys
import bpy
import numpy as np


def axes(points):
    return points[..., [0, 2, 1]] * np.array([1, -1, 1], 'f')


def build(data):
    mesh = bpy.data.meshes.new('GNM Head')
    base = axes(data['vertices'])
    mesh.from_pydata(base.tolist(), [], data['quads'].tolist())
    mesh.update()
    uv = mesh.uv_layers.new(name='GNM UV')
    uv.data.foreach_set('uv', data['uv'].astype('f').ravel())
    obj = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.shape_key_add(name='Basis')
    for name, delta in zip(data['names'], axes(data['deltas']), strict=True):
        key = obj.shape_key_add(name=str(name), from_mix=False)
        key.data.foreach_set('co', (base + delta).astype('f').ravel())
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    return obj


if __name__ == '__main__':
    source, dest = map(Path, sys.argv[sys.argv.index('--') + 1:])
    if dest.exists() or dest.suffix != '.blend':
        raise ValueError('Provide a new .blend path')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with np.load(source, allow_pickle=False) as data:
        obj = build(data)
        bpy.ops.wm.save_as_mainfile(filepath=str(dest.resolve()), compress=True)
        bpy.ops.wm.open_mainfile(filepath=str(dest.resolve()), use_scripts=False)
        keys = bpy.context.scene.objects[0].data.shape_keys.key_blocks
        if len(keys) != len(data['names']) + 1:
            raise ValueError('Lost keys')
        coords = np.empty_like(data['vertices'], dtype='f')
        for name, delta in zip(data['names'], data['deltas'], strict=True):
            keys[str(name)].data.foreach_get('co', coords.ravel())
            np.testing.assert_allclose(coords, axes(data['vertices'] + delta), atol=1e-6)
        print('Verified', len(keys) - 1, 'reopened shape keys')
