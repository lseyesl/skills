"""Blender CPU test: evaluated shape keys and control matrices on a moving platform."""
from pathlib import Path
import sys
import bpy
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from shot_checks import run

scene = bpy.context.scene
bpy.ops.object.empty_add()
plane = bpy.context.object
mesh = bpy.data.meshes.new('surface')
mesh.from_pydata([(0,0,0), (0,1,0), (1,0,0)], [], [(0,1,2)])
obj = bpy.data.objects.new('hand', mesh)
scene.collection.objects.link(obj)
obj.parent = plane
obj.shape_key_add(name='Basis')
key = obj.shape_key_add(name='sleeve')
key.data[2].co.z = -0.1
bpy.ops.object.armature_add()
arm = bpy.context.object
arm.parent = plane
plan = dict(checks=[
    dict(kind='contact', id='grip', frames=[1,3], mesh=obj.name, vertex=0, plane=plane.name,
         distance_m=.002, degrees=10, penetration_m=.001),
    dict(kind='control', id='foot', frames=[1,3], substeps=2, mode='lock', armature=arm.name,
         bone=arm.pose.bones[0].name, support=plane.name, distance_m=.002, degrees=1)])
for f in (1,2,3):
    plane.location.x = f
    plane.keyframe_insert('location', frame=f)
assert run(scene, plan)['status'] == 'PASS'
for f in (1,2,3):
    key.value = float(f == 2)
    key.keyframe_insert('value', frame=f)
    arm.location.x = .1 * (f == 2)
    arm.keyframe_insert('location', frame=f)
result = run(scene, plan)['checks']
assert result['grip']['status'] == result['foot']['status'] == 'REVISE'
assert any(f['kind'] == 'penetration' and f['frame'] == 2 for f in result['grip']['findings'])
assert len(result['foot']['measures']) == 4
print('SHOT_CHECKS_OK')

# Concentric shells never touch. A short outward ray previously missed 30 mm.
bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=33, radius=.2)
coat = bpy.context.object
bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=33, radius=.2)
body = bpy.context.object
body.scale = (.975,)*3
case = dict(id='sleeve', kind='layers', frames=[1,2], outer=coat.name,
            inner=body.name, mode='closed', substeps=2)
def layers():
    return run(scene, dict(checks=[case]))['checks']['sleeve']

assert layers()['status'] == 'PASS'
# A single buried vertex out of 2,000+ must not round down to a pass.
vertex = coat.data.vertices[1]
original = vertex.co.copy()
vertex.co *= .93
coat.data.update()
single = layers()['measures'][0]
assert single['buried'] == 1 and single['buried']/single['vertices'] < .002 and single['failed']
vertex.co = original
coat.data.update()
body.scale = (1.15,)*3
report = layers()
assert report['status']=='REVISE' and len(report['measures'])==3
assert .029 < report['measures'][0]['worst_m'] < .031
assert report['measures'][0]['buried'] == len(coat.data.vertices)
body.location.x = .1
case['mode'] = 'intersection'
assert layers()['measures'][0]['intersections'] > 0
case.update(inner='hand',mode='closed')
try:
    layers()
except ValueError as error:
    assert 'closed' in str(error)
else:
    raise AssertionError('Open mesh was accepted as a volume')
print('WARDROBE_CHECKS_OK')
