"""Small synthetic BVH for sampler, cycle and world-delta IO. No production rig or visual claims."""
import bpy
import json
import math
from pathlib import Path
import runpy
import sys
import tempfile

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'


def execute(name, *args):
    sys.argv = ['blender','--',*map(str,args)]
    runpy.run_path(str(SCRIPTS / name), run_name='__main__')


def clip(path):
    nodes = dict(Spine=(0,.1,0), Spine1=(0,.3,0), Neck=(0,.5,0), Head=(0,.6,0))
    for side, x in [('Left',-.1),('Right',.1)]:
        for role, h, z in [('Shoulder',.44,0),('Arm',.4,0),('ForeArm',.18,0),('Hand',.01,.1),
                           ('UpLeg',0,0),('Leg',-.44,.05),('Foot',-.9,0),('ToeBase',-1,.1)]:
            nodes[side+role] = (x,h,z)
    lines = ['HIERARCHY','ROOT Hips','{','OFFSET 0 1 0',
             'CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation']
    for name, (x,y,z) in nodes.items():
        lines += ['JOINT '+name,'{',f'OFFSET {x} {y} {z}',
                  'CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation',
                  'End Site','{','OFFSET 0 0 .05','}','}']
    lines += ['}', 'MOTION','Frames: 72','Frame Time: 0.041666667']
    for i in range(72):
        row = [0,.02*math.cos(i*math.pi/6),0,0,i/10,0]
        for name in nodes:
            phase = (i + 12*name.startswith('Left')) % 24
            lift = .14 if name.endswith(('Foot','ToeBase')) and 4 <= phase < 12 else 0
            row.extend([0,lift,0,0,0,0])
        lines.append(' '.join(map(str,row)))
    path.write_text('\n'.join(lines)+'\n')


def rig(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = bpy.context.object
    def add(name, z, x=0):
        b = arm.data.edit_bones.new(name)
        b.head, b.tail = (x,0,z),(x,.05,z)
        return name
    roles = dict(spine=[add('spine',1.2)], neck=add('neck',1.4), head=add('head',1.5))
    add('CTRL_root',0)
    add('CTRL_torso',1)
    for side,x in [('l',-.1),('r',.1)]:
        for name,z in [('thigh',1),('calf',.55),('foot',.1),('toe',0)]:
            roles[name+'_'+side] = add(name+'_'+side,z,x)
        for name in ('CTRL_foot','CTRL_knee','CTRL_toe','MCH_heel','MCH_ballpiv',
                     'CTRL_FK_hand','CTRL_FK_upperarm','CTRL_FK_lowerarm'):
            add(name+'_'+side,.1,x)
    bpy.ops.object.mode_set(mode='OBJECT')
    arm['control_rig_map'] = json.dumps(roles)
    bpy.ops.wm.save_as_mainfile(filepath=str(path))


with tempfile.TemporaryDirectory() as d:
    src, data, cycle, target, dst = [Path(d)/name for name in
        ('test.bvh','data.json','fit.json','rig.blend','result.blend')]
    clip(src)
    execute('mocap_features.py',src,data,'--map','bvh')
    assert len(json.loads(data.read_text())['data']) == 72
    sys.argv = ['cycle_fit.py',str(data),str(cycle)]
    runpy.run_path(str(SCRIPTS/'cycle_fit.py'),run_name='__main__')
    assert json.loads(cycle.read_text())['kind'] == 'walk'
    rig(target)
    execute('retarget_world_delta.py',target,src,dst,'--src_map','bvh')
    bpy.ops.wm.open_mainfile(filepath=str(dst), use_scripts=False)
    scene = bpy.context.scene
    assert scene.frame_end - scene.frame_start == 71
    torso = next(a for a in bpy.data.objects if 'control_rig_map' in a).pose.bones['CTRL_torso']
    scene.frame_set(scene.frame_start)
    start = torso.rotation_quaternion.copy()
    scene.frame_set(scene.frame_end)
    assert start.rotation_difference(torso.rotation_quaternion).angle > .01
    print('WORLD_DELTA_ROUNDTRIP_OK')
