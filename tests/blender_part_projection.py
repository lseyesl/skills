"""Run with host Python: python tests/blender_part_projection.py"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def fixture(path):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)

    def cube(name, xyz, scale, tagged=False):
        bpy.ops.mesh.primitive_cube_add(location=xyz, scale=scale)
        obj = bpy.context.object
        obj.name = name
        obj.data.materials.append(bpy.data.materials.get(name[:3]) or bpy.data.materials.new(name[:3]))
        if tagged:
            attr = obj.data.attributes.new('label', 'INT', 'FACE')
            for face in attr.data:
                face.value = 7
        return obj

    body = cube('Body', (0, 0, 5), (4, .5, 5))
    left = cube('Tag.L', (-.5, -1, 7), (.5, .2, 1), True)
    right = cube('Tag.R', (.5, -1, 7), (.5, .2, 1), True)
    cube('Cover', (0, -2, 7), (1.5, .1, 1.5))
    bpy.ops.wm.save_as_mainfile(filepath=str(path/'split.blend'))
    bpy.ops.object.select_all(action='DESELECT')
    for obj in (body, left, right):
        obj.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    bpy.ops.wm.save_as_mainfile(filepath=str(path/'joined.blend'))


def regression():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root/'skills/blender-python-modeling/scripts'))
    import part_projection as pp
    runs = root/'evals/runs'
    runs.mkdir(parents=True, exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix='part-projection-', dir=runs))
    subprocess.run(['blender', '-b', '--factory-startup', '--python-exit-code', '1',
                    '-P', str(Path(__file__).resolve()), '--', str(path)], check=True)

    def job(name, exclude=('Cover',), **mapping):
        parts = [dict(id=str(dx), targets={'front': [[x+dx, y] for x, y in
                 [(-10, 20), (10, 20), (10, 40), (-10, 40)]]}, **mapping) for dx in (0, 5)]
        config = path/f'{name}.json'
        config.write_text(json.dumps(dict(parts=parts, resolution=100, exclude=exclude)))
        return config, path/name

    split, prefix, covered, removed = pp.analyze_many(path/'split.blend', [
        job('split', objects=['Tag.L', 'Tag.R']), job('prefix', prefixes=['Tag.']),
        job('covered', (), prefixes=['Tag.']),
        job('removed', ('Cover', 'Tag.L', 'Tag.R'), prefixes=['Tag.'])])
    material, attribute = pp.analyze_many(path/'joined.blend', [
        job('material', materials=['Tag']), job('attribute', attributes={'label': 7})])
    for report in (split, prefix, material, attribute):
        exact, shifted = report['parts']
        assert exact['views'] == split['parts'][0]['views']
        assert exact['iou'] == 1 and exact['error_pct'] == 0
        assert exact['views']['back']['status'] == 'occluded'
        assert shifted['center_pct'] == 5 and shifted['shape_pct'] == 0
        assert shifted['iou'] == .6 and shifted['error_pct'] > 0
    assert covered['parts'][0]['status'] == 'occluded'
    assert covered['parts'][0]['views']['front']['occlusion'] == 1
    assert removed['parts'][0]['status'] == 'missing'
    assert removed['parts'][0]['error_pct'] is None
    print('Passed part projection regression', path)


if __name__ == '__main__':
    if '--' in sys.argv:
        fixture(Path(sys.argv[-1]))
    else:
        regression()
