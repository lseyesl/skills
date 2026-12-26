"""Bake Ajian features on writable humanoid FK hosts. Blender, never host Python."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ajian_pose import channels, local_rotation
from ajian_targets import solve


def gnm():
    names = dict(hips='hips', spine='spine_1', chest='spine_3', neck='neck', head='head')
    for side in ('left', 'right'):
        for key, part in zip(('Shoulder','UpperArm','LowerArm','Hand','UpperLeg','LowerLeg','Foot','Toes'),
                             ('shoulder','arm','elbow','hand','leg','knee','foot','toe_base')):
            names[side+key] = side+'_'+part
        for digit in ('Thumb','Index','Middle','Ring','Little'):
            parts = ('Metacarpal','Proximal','Distal') if digit == 'Thumb' else ('Proximal','Intermediate','Distal')
            for i, part in enumerate(parts, 1):
                d = 'pinky' if digit == 'Little' else digit.lower()
                names[side+digit+part] = f'{side}_hand_{d}_{i}'
    return names


def load(a):
    bpy.ops.wm.open_mainfile(filepath=str(a.host.resolve()), use_scripts=False)
    arms = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
    if a.armature:
        arms = [o for o in arms if o.name == a.armature]
    if len(arms) != 1:
        raise ValueError('Select one armature with --armature')
    arm = arms[0]
    if arm.matrix_world.determinant() <= 0 or any(abs(v-1) > 1e-4 for v in arm.matrix_world.to_scale()):
        raise ValueError('Apply object scale on a copy first')
    return arm


def bake(a):
    dest = a.out.resolve()
    report = dest.with_suffix('.readback.json')
    if dest.suffix != '.blend' or dest.exists() or report.exists():
        raise ValueError('Use new .blend and report paths')
    fe = json.loads(a.features.read_text())
    if not 1 <= a.fps <= 240 or fe.get('schema') != 'ajian-fk-1':
        raise ValueError('Invalid rate or features')
    arm = load(a)
    name = arm.name
    bones = arm.pose.bones
    if a.map == 'gnm':
        mapping = gnm()
    elif a.map == 'dollkit':
        mapping = {k: k[0].upper()+k[1:] for k in fe['names'] if k[0].upper()+k[1:] in bones}
    else:
        mapping = json.loads(Path(a.map).read_text())
    needed = {'hips','head'} | {s+k for s in ('left','right') for k in
              ('UpperArm','LowerArm','Hand','UpperLeg','LowerLeg','Foot')}
    if not needed.issubset(mapping):
        raise ValueError('Missing roles '+str(sorted(needed-set(mapping))))
    for i, role in enumerate(fe['names']):
        if role not in mapping:
            continue
        parent = fe['parents'][i]
        while parent and parent not in mapping:
            parent = fe['parents'][fe['names'].index(parent)]
        if parent and mapping[parent] not in [b.name for b in bones[mapping[role]].parent_recursive]:
            raise ValueError('Check parent of '+role)
    def point(role):
        return arm.matrix_world @ bones[mapping[role]].bone.head_local
    up = Vector((0,0,1))
    left = point('leftUpperLeg') - point('rightUpperLeg')
    left.z = 0
    left.normalize()
    front = Vector(a.forward)
    if not all(math.isfinite(x) for x in front) or abs(front.z) > 1e-5 or not front.length:
        raise ValueError('Use a horizontal forward vector')
    front.normalize()
    if abs(front.dot(left)) > .1 or left.length < .99:
        raise ValueError('Check hip axis')
    left = (left - front*left.dot(front)).normalized()
    if (point('leftUpperArm')-point('rightUpperArm')).dot(left) <= 0:
        raise ValueError('Left/right mismatch')
    for side in ('left','right'):
        if side+'Toes' in mapping and (point(side+'Toes')-point(side+'Foot')).dot(front) <= 0:
            raise ValueError('Check forward axis and toes')
    basis = Matrix((-left, -front, up)).transposed()
    slots = channels(arm, fe, mapping, basis)
    ratio = sum((point(s+'UpperLeg')-point(s+'Foot')).length for s in ('left','right'))/(2*fe['leg'])
    if not math.isfinite(ratio) or ratio <= 0:
        raise ValueError('Invalid leg scale')
    hip = bones[mapping['hips']]
    if hip.bone.use_connect or any(hip.lock_location):
        raise ValueError('Use a free pelvis control')
    if arm.animation_data:
        if any(not t.mute for t in arm.animation_data.nla_tracks):
            raise ValueError('Isolate active NLA tracks on a copy')
        if arm.animation_data.action:
            arm.animation_data.action.use_fake_user = True
            arm.animation_data.action = None
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = a.fps, 1
    scene.frame_start, scene.frame_end = 1, 1+round(fe['duration']*a.fps)
    rows = fe['data']
    if len(rows)<2 or scene.frame_end<2 or not math.isfinite(fe['duration']):
        raise ValueError('Clip too short for target frame rate')
    if len(fe['names'])!=51 or len(set(fe['names']))!=51 or any(
            len(row['local_xyzw'])!=51 or len(row['hips'])!=3
            or not all(math.isfinite(v) for v in row['hips'])
            or any(len(q)!=4 or not abs(sum(v*v for v in q)-1)<.01 for q in row['local_xyzw'])
            for row in rows):
        raise ValueError('Invalid FK channels')
    base = Vector(fe['rest']['hips'])
    inv = (arm.matrix_world @ hip.bone.matrix_local).to_3x3().inverted()
    tasks = json.loads(a.targets.read_text()) if a.targets else []
    eyes, residuals, used = {}, {}, set()
    for task in tasks:
        lo, hi = task['frames']
        key = task['id']
        gaze = task['kind'] == 'gaze'
        channel = task['bone'] if gaze else task['side']
        if not 1 <= lo <= hi <= scene.frame_end:
            raise ValueError('Invalid target interval')
        group = {(task['kind'],channel,i) for i in range(lo,hi+1)}
        if (not 1 <= lo <= hi <= scene.frame_end or key in residuals or group & used
                or task['target'] not in scene.objects or (not gaze and task['pole'] not in scene.objects)):
            raise ValueError('Check target interval, IDs, objects or ownership')
        used |= group
        residuals[key] = []
        if gaze:
            eye = bones[channel]
            if channel in slots or eye.constraints or any(eye.lock_rotation) or (arm.animation_data and any(
                    d.data_path.startswith(eye.path_from_id()+'.') for d in arm.animation_data.drivers)):
                raise ValueError('Use a free eye control')
            eye.rotation_mode = 'QUATERNION'
            eyes[channel] = eye.rotation_quaternion.copy()
    prev, expected, path = {}, [], []
    for frame in range(1, scene.frame_end+1):
        if tasks:
            scene.frame_set(frame)
        t = (frame-1)*(len(rows)-1)/(scene.frame_end-1)
        i = min(int(t), len(rows)-2)
        pos = Vector(rows[i]['hips']).lerp(Vector(rows[i+1]['hips']), t-i)
        drift = (Vector(rows[-1]['hips'])-Vector(rows[0]['hips'])) * (t/(len(rows)-1))
        drift.z = 0
        path.append(list((basis @ drift)*ratio))
        if a.owner == 'path':
            pos -= drift
        hip.location = inv @ (basis @ (pos-base))*ratio
        hip.keyframe_insert('location',frame=frame)
        for bone, (idx, change) in slots.items():
            q = local_rotation(rows, idx, t, change)
            bones[bone].rotation_quaternion = q
        for bone, q in eyes.items():
            bones[bone].rotation_quaternion = q
        if tasks:
            for task_id, value in solve(arm, mapping, tasks, frame, scene).items():
                if not math.isfinite(value) or value > .05:
                    raise ValueError(f"Target {task_id} at {frame} residual {value}")
                residuals[task_id].append(value)
        for bone in (*slots, *eyes):
            q = bones[bone].rotation_quaternion.copy()
            if bone in prev and prev[bone].dot(q) < 0:
                q.negate()
            prev[bone] = q
            bones[bone].rotation_quaternion = q
            bones[bone].keyframe_insert('rotation_quaternion', frame=frame)
        expected.append((hip.location.copy(), prev.copy()))
    arm.animation_data.action.name = 'Ajian.' + dest.stem
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(dest))
    bpy.ops.wm.open_mainfile(filepath=str(dest), use_scripts=False)
    obj = bpy.data.objects[name]
    scene = bpy.context.scene
    measured = {key: [] for key in residuals}
    worst, peak = 0., 0
    for frame, (p, qs) in enumerate(expected,1):
        scene.frame_set(frame)
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones
        err = (evaluated[mapping['hips']].location-p).length
        for n,q in qs.items():
            actual = evaluated[n]
            if not all(math.isfinite(v) for row in actual.matrix for v in row):
                raise ValueError('Non-finite evaluated pose')
            err = max(err, abs(1-abs(q.dot(actual.rotation_quaternion))))
        for task in tasks:
            lo, hi = task['frames']
            if not lo <= frame <= hi:
                continue
            target = obj.matrix_world.inverted() @ scene.objects[task['target']].matrix_world.translation
            if task['kind'] == 'gaze':
                eye = evaluated[task['bone']]
                value = math.degrees((eye.matrix.to_3x3() @ Vector(task['axis'])).angle(target-eye.head))
                limit = .05
            else:
                role = task['side']+('Foot' if task['kind']=='plant' else 'Hand')
                end = evaluated[mapping[role]]
                value = (end.matrix @ Vector(task.get('offset',[0,0,0]))-target).length
                limit = .001
            if not math.isfinite(value) or value > limit:
                raise ValueError(f'Failed target readback at {frame}: {value}')
            measured[task['id']].append(value)
        if err > worst:
            worst, peak = err, frame
    if worst > 1e-5:
        raise ValueError('Failed channel roundtrip')
    receipt = dict(host_sha256=hashlib.sha256(a.host.read_bytes()).hexdigest(),
                   features_sha256=hashlib.sha256(a.features.read_bytes()).hexdigest(),
                   output_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),
                   targets_sha256=hashlib.sha256(a.targets.read_bytes()).hexdigest() if a.targets else None,
                   armature=name, target_residuals=measured, mapping=mapping,
                   missing=sorted(set(fe['names'])-set(mapping)),
                   leg_ratio=ratio, owner=a.owner, fps=a.fps, samples=len(expected),
                   path_m=path if a.owner == 'path' else [], channel_error=worst,
                   worst_frame=peak, channel_readback=True, contact_review='required',
                   visual_review='required')
    with report.open('x') as f:
        json.dump(receipt, f, allow_nan=False, indent=2)
    print('AJIAN_READBACK',name,len(slots),len(expected),worst)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for key in ('host','features','out'):
        p.add_argument(key,type=Path)
    p.add_argument('--armature')
    p.add_argument('--targets', type=Path)
    p.add_argument('--map',required=True,help='gnm, dollkit or explicit role-to-FK-bone JSON')
    p.add_argument('--fps',type=int,default=24)
    p.add_argument('--forward',nargs=3,type=float,default=[0,-1,0])
    p.add_argument('--owner',choices=('hips','path'),default='hips')
    bake(p.parse_args(sys.argv[sys.argv.index('--')+1:]))
