"""blender -b --factory-startup --python-exit-code 1 -P tests/blender_geometry_diagnostics.py"""
import json
from pathlib import Path
import sys
import tempfile

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/blender-python-modeling/scripts'))
import geometry_diagnostics as diagnostic


def mesh(name, vertices, faces):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def fixture(mode, crossings=(True,)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    vertices, faces = [], []
    for index, active in enumerate(crossings):
        x = 8 * index
        y = 0 if active else 3
        a = [(x-2, 0, -2), (x+2, 0, -2), (x, 0, 2)]
        b = [(x-.5, y-1, 0), (x+.5, y-1, 0), (x, y+1, 0)]
        if mode == 'split':
            mesh('A', a, [(0, 1, 2)])
            mesh('B', b, [(0, 1, 2)])
            return
        i = len(vertices)
        vertices.extend(a + b)
        faces.extend([(i, i+1, i+2), (i+3, i+4, i+5)])
        if mode == 'connected':
            faces.append((i, i+1, i+3))
    return mesh('Body', vertices, faces)


def inspect(frame=1, baseline=None):
    return diagnostic.summarize(diagnostic.scan(frame, 'front'), baseline, 1)


def test_categories():
    for mode, category in zip(('connected', 'joined', 'split'), diagnostic.CATEGORIES):
        fixture(mode)
        row = inspect()
        assert sum(row['counts'].values()) == row['counts'][category] == 1, row
        assert row['groups'][0]['visibility'] == 'visible_candidate', row
        assert row['groups'][0]['examples'][0]['world_xyz'] == (0, 0, 0), row
    cover = mesh('Cover', [(-3,-2,-3), (3,-2,-3), (0,-2,3)], [(0,1,2)])
    assert inspect()['groups'][0]['visibility'] == 'occluded_sample'
    cover.hide_render = True
    assert inspect()['groups'][0]['visibility'] == 'visible_candidate'


def test_duplicate_faces():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mesh('A', [(-2, 0, -2), (2, 0, -2), (0, 0, 2)], [(0, 1, 2), (0, 1, 2)])
    mesh('B', [(-.5, -1, 0), (.5, -1, 0), (0, 1, 0)], [(0, 1, 2)])
    row = inspect()
    assert row['counts']['between_objects'] == 2
    assert len(row['groups'][0]['examples']) == 1


def test_baseline():
    runs = ROOT / 'evals/runs'
    runs.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='geometry-diagnostics-', dir=runs))
    base, model, report = [directory / name for name in ('base.blend', 'model.blend', 'report.json')]
    fixture('connected', (True, True, False))
    bpy.ops.wm.save_as_mainfile(filepath=str(base))
    obj = fixture('connected', (True, False, True))
    obj.keyframe_insert(data_path='location', frame=1)
    obj.location.y = 5
    obj.keyframe_insert(data_path='location', frame=8)
    bpy.ops.wm.save_as_mainfile(filepath=str(model))
    diagnostic.main(['--input', str(model), '--baseline', str(base),
                     '--output', str(report), '--frames', '1', '8'])
    data = json.loads(report.read_text())
    assert data['baseline']['counts']['same_component'] == 2
    first, last = data['frames']
    assert first['changes'] == last['changes'] == dict(persistent=1, new=1, disappeared=1)
    assert [first['frame'], last['frame']] == [1, 8]
    for group in last['groups']:
        y = group['examples'][0]['world_xyz'][1]
        assert y == (0 if group['change'] == 'disappeared' else 5)
    baseline = diagnostic.scan(1, 'front')
    fixture('joined', (True, False, True))
    mismatch = inspect(baseline=baseline)
    assert mismatch['comparison']['Body'] == 'topology_mismatch'
    assert mismatch['changes'] == dict(uncompared_current=2, uncompared_baseline=2)
    print('Report:', report.relative_to(ROOT))


if __name__ == '__main__':
    test_categories()
    test_duplicate_faces()
    test_baseline()
    print('Geometry diagnostic tests passed')
