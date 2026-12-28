"""Opt-in Blender integration: no network, weights, external scene or package install."""
from pathlib import Path
import os
import sys
import tempfile
import math
import json
import uuid
import bpy
import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from dollkit_adapter import KIT, measured_loft, attach_part, audit, preview_outfit
sys.path.insert(0, str(KIT))
out = Path(os.environ.get('SKILLS_TEST_TMP', tempfile.gettempdir())) / ('dk-' + uuid.uuid4().hex)
out.mkdir(parents=True)
print("DOLLKIT_TEST", out)
os.environ['DOLLKIT_HOME'] = str(out / 'cache')
from dollkit import geom, rig, views
from dollkit.scene import Doll

def expect_failure(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Invalid input accepted")

v = views.Views(10, 20, 30, 50)
assert np.allclose(v.fs(3, 13, 40), (3, 10, 7))
s = rig.Skeleton()
s.add('Hips', None, (0,0,0), (0,50,0))
s.add('Head', 'Hips', (0,50,0), (0,100,0))
d = Doll('Probe', s, scale=.002)
mat = geom.mat('Paint')
for name, radius, y, parent in [('Core',13,0,'Hips'), ('Cap',15,58,'Head'), ('Spare',16,58,'Head')]:
    mesh = geom.tube([(0,y,0), (0,y+28,0)], radius, 'Paint', nu=10)
    weight = rig.Weights(s, len(mesh.V)).add(parent, np.ones(len(mesh.V))).done()
    d.part(name, mesh, weight, geom.MATLIST, lambda _: {'base':'#5488cc'})
    d.item(name, name, 'Body' if name == 'Core' else 'Hat', [name], worn=name != 'Spare')
d.clip('idle', 1., lambda t: {'Head': (0, 8*math.sin(2*math.pi*t), 0)}, fps=24)
manifest = d.export(str(out))
with preview_outfit(manifest, d.objs, {'Hat':'Spare'}) as visible:
    assert visible == {'Core', 'Spare'}
    assert d.objs['Cap'].hide_render and d.objs['Spare'].visible_get()
assert d.objs['Spare'].hide_render and not d.objs['Cap'].hide_viewport
try:
    with preview_outfit(manifest, d.objs, {'Hat':None}) as visible:
        assert visible == {'Core'}
        raise ValueError('forced preview error')
except ValueError as err:
    assert str(err) == 'forced preview error'
assert d.objs['Spare'].hide_render and not d.objs['Cap'].hide_viewport
r = audit(out, ['idle'])
assert r['visible'] == ['Cap','Core'] and set(r['joints']) == {'Head','Hips'}
expect_failure(lambda: audit(out, ['missing']))
# Two valid slot choices, but package declares the wrong default relative to the GLB.
path = out / 'manifest.json'
original = path.read_bytes()
bad = json.loads(original)
for part in bad['items']:
    if part['slot'] == 'Hat':
        part['wornByDefault'] = not part['wornByDefault']
path.write_text(json.dumps(bad))
expect_failure(lambda: audit(out))
path.write_bytes(original)
# Hybrid path: preserve an existing host, including its rest pose and animation.
host = d.arm
before = tuple(host.data.bones.keys())
args = host, 'Accessory', mesh, {mat: d.objs['Cap'].data.materials[0]}, weight
expect_failure(lambda: attach_part(*args, ['Hips','unknown'], scale=.002))
obj = attach_part(*args, ['Hips','Head'], scale=.002)
assert obj.find_armature() == host and len(obj.data.uv_layers)==1
assert np.allclose(obj.data.vertices[0].co, d._b(mesh.V[0]))
assert tuple(host.data.bones.keys()) == before and host.animation_data.nla_tracks
assert len([o for o in bpy.data.objects if o.type=='ARMATURE']) == 1
# Real front/side reconstruction, including a mirrored side view.
rows = [(40, 5, 15, 16, 24), (20, 4, 16, 17, 23)]
expect_failure(lambda: measured_loft(v, rows[::-1], 'Paint'))
expect_failure(lambda: measured_loft(v, rows, 'Paint', segments=3))
expect_failure(lambda: measured_loft(v, [(40, 5, 5, 16, 24), rows[1]], 'Paint'))
for side in ('left', 'right'):
    source = views.Views(10, 20, 30, 50, side_faces=side)
    panel = measured_loft(source, rows, 'Paint', segments=12, caps=True)
    assert np.allclose(np.ptp(panel.V, axis=0), [12, 20, 8])
    item = attach_part(host, 'Panel-' + side, panel, {mat: d.objs['Cap'].data.materials[0]},
                       np.ones((len(panel.V), 1)), ['Hips'], scale=.002)
    assert item.find_armature() == host and len(item.data.polygons) == 36
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(item.data)
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert bm.calc_volume(signed=True) > 0
    bm.free()
bpy.ops.wm.open_mainfile(filepath=str(out/'Probe.blend'), use_scripts=False)
with preview_outfit(manifest, bpy.context.scene.objects, {'Hat': 'Spare'}):
    assert not bpy.data.objects['Spare'].hide_render
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(out/'Probe_dressed.glb'))
assert bpy.data.objects.get('Cap') and not bpy.data.objects.get('Spare')
arm = next(o for o in bpy.data.objects if o.type=='ARMATURE')
assert bpy.data.actions and arm.animation_data
def head_at(frame):
    bpy.context.scene.frame_set(frame)
    return arm.pose.bones['Head'].matrix.copy()
assert head_at(0) != head_at(6)
print("DOLLKIT_ROUNDTRIP_OK")
