"""Run with Blender in factory startup. Build neutral controls, bake and reopen the result."""
import bpy
import json
from pathlib import Path
import runpy
import sys
import tempfile

script = Path(__file__).resolve().parents[1] / 'scripts/apply_gait_controls.py'
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.object.armature_add(enter_editmode=True)
arm = bpy.context.object
bones = arm.data.edit_bones
bones.remove(bones[0])


def bone(name, x, y, z):
    b = bones.new(name)
    b.head, b.tail = (x,y,z), (x,y,z+.05)
    return name


cfg = dict(armature=arm.name, root=bone('root',0,0,0), body=bone('body',0,0,.7),
           foot={}, hip={}, ankle={}, pivots={})
for side, x in [('l',-.1),('r',.1)]:
    cfg['foot'][side] = bone(side+'foot',x,0,.07)
    cfg['hip'][side] = bone(side+'hip',x,0,.7)
    cfg['ankle'][side] = bone(side+'ankle',x,0,.07)
    cfg['pivots'][side] = dict(heel=bone(side+'heel',x,-.08,0), ball=bone(side+'ball',x,.12,0))
bpy.ops.object.mode_set(mode='OBJECT')
with tempfile.TemporaryDirectory() as d:
    src, dst, controls = [str(Path(d) / name) for name in ('rig.blend','motion.blend','map.json')]
    Path(controls).write_text(json.dumps(cfg))
    bpy.ops.wm.save_as_mainfile(filepath=src)
    sys.argv = ['blender','--',src,dst,'walk','--controls',controls,'--frames','48']
    runpy.run_path(str(script), run_name='__main__')
    bpy.ops.wm.open_mainfile(filepath=dst, use_scripts=False)
    scene = bpy.context.scene
    assert scene.frame_end == 48
    values = []
    for f in range(1,49):
        scene.frame_set(f)
        values.append(bpy.data.objects[cfg['armature']].pose.bones['body'].matrix.translation.z)
    assert max(values)-min(values) > .001
    print('GAIT_ROUNDTRIP_OK')
    data = []
    for frame in range(24):
        row = dict(hips=[0,0,1-.01*min(frame,23-frame)], hips_rot=[0,0,0], chest_rot=[0,0,0])
        for side, x in [('l',-.13),('r',.13)]:
            row['ank_'+side] = [x,0,.1]
            row['ball_'+side] = [x,.15,0]
            row['fpitch_'+side] = 0
        data.append(row)
    features = Path(d)/'features.json'
    features.write_text(json.dumps(dict(fps=24,leg=.9,forward=[0,1,0],data=data)))
    target = str(Path(d)/'transfer.blend')
    sys.argv = ['blender','--',src,str(features),target,'--controls',controls,'--frames','24']
    runpy.run_path(str(script.with_name('retarget_features_controls.py')), run_name='__main__')
    bpy.ops.wm.open_mainfile(filepath=target, use_scripts=False)
    scene = bpy.context.scene
    def height(f):
        scene.frame_set(f)
        return bpy.data.objects[cfg['armature']].pose.bones['body'].matrix.translation.z
    assert scene.frame_end == 24 and height(1) > height(12)
    assert abs(height(1) - height(24)) < .001
    print('RETARGET_ROUNDTRIP_OK')
    mapping = Path(d)/'roles.json'
    mapping.write_text(json.dumps({'body':'body'}))
    for path, source, expected in [(dst, controls, 48), (target, features, 24)]:
        report = path + '.readback.json'
        sys.argv = ['blender','--','--host',src,'--output',path,'--source',str(source),
                    '--map',str(mapping),'--armature',cfg['armature'],'--receipt',report]
        runpy.run_path(str(script.with_name('readback_motion.py')), run_name='__main__')
        result = json.loads(Path(report).read_text())
        assert result['samples'] == expected and result['peak_matrix_delta']['body'] > .001
    print('PROJECT_READBACK_OK')
