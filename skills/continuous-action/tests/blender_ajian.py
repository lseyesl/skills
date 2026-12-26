"""Exercise a real DollKit rig, targets, clothing and FK reload using an external source bundle."""
import json
from pathlib import Path
import sys
import runpy

import bpy
import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE.parent/'blender-python-modeling/scripts/dollkit'))
from dollkit import rig, geom
from dollkit.scene import Doll

root = Path(sys.argv[sys.argv.index('--')+1]).resolve()
s = rig.Skeleton()
s.add('Hips', None, (0,500,0), (0,600,0))
s.add('Spine','Hips',(0,600,0),(0,690,0))
s.add('Chest','Spine',(0,690,0),(0,770,0))
s.add('Head','Chest',(0,770,0),(0,990,0))
s.add('Eye','Head',(30,840,50),(30,840,90))
for side,x in [('Left',1),('Right',-1)]:
    for parent, roles, pts in [
        ('Chest',['UpperArm','LowerArm','Hand'],[(90,740,0),(170,590,5),(250,460,5),(270,410,0)]),
        ('Hips',['UpperLeg','LowerLeg','Foot','Toes'],[(55,500,0),(55,270,24),(55,55,0),(55,20,70),(55,20,90)])]:
        for role,a,b in zip(roles,pts,pts[1:]):
            s.add(side+role,parent,(a[0]*x,*a[1:]),(b[0]*x,*b[1:]))
            parent = side+role
d = Doll('Trial',s,scale=.001)
geom.mat('Paint')
for name,r in [('Body',60),('Coat',68)]:
    mesh = geom.tube([(0,560,0),(0,720,0)],r,'Paint',nu=12)
    w = rig.Weights(s,len(mesh.V)).add('Chest',np.ones(len(mesh.V))).done()
    d.part(name,mesh,w,geom.MATLIST,lambda _:dict(base='#788899'))
    d.item(name,name,name,[name])
for name, xyz in [('Cup',(-.16,-.14,.64)),('Elbow',(-.42,.12,.35)),
                  ('LightPoint',(.24,-1.,.85)),('Mark',(.05,-.05,.14)),('Knee',(.05,-.3,.3))]:
    target = bpy.data.objects.new(name,None)
    bpy.context.scene.collection.objects.link(target)
    target.location = xyz
bpy.ops.wm.save_as_mainfile(filepath=str(root/'rig.blend'))
plan = [dict(kind='grip',id='take',frames=[5,9],side='right',target='Cup',pole='Elbow'),
        dict(kind='plant',id='step',frames=[5,9],side='left',target='Mark',pole='Knee'),
        dict(kind='gaze',id='look',frames=[5,9],bone='Eye',target='LightPoint',axis=[0,1,0])]
(root/'targets.json').write_text(json.dumps(plan))
sys.argv = ['blender','--',str(root/'rig.blend'),str(root/'gesture/features.json'),str(root/'take.blend'),
            '--map','dollkit','--targets',str(root/'targets.json')]
runpy.run_path(str(HERE/'scripts/ajian_bake.py'),run_name='__main__')
result = json.loads((root/'take.readback.json').read_text())
assert result['samples']==73 and result['channel_readback'] and len(result['missing'])==33
arm = bpy.data.objects[result['armature']]
for f in range(5,10):
    bpy.context.scene.frame_set(f)
    for joint,goal in [('RightHand','Cup'),('LeftFoot','Mark')]:
        assert (arm.pose.bones[joint].head-bpy.data.objects[goal].location).length < 1e-5
    eye = arm.pose.bones['Eye']
    assert (eye.tail-eye.head).angle(bpy.data.objects['LightPoint'].location-eye.head) < .001
for part in ('Body','Coat'):
    assert bpy.data.objects[part].modifiers[0].object == arm
print('DOLLKIT_AJIAN_TARGETS_OK')
