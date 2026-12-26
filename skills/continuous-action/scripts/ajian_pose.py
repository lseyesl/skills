"""Blender helpers for retargeting local rotations without keying driven bones."""
import math
from mathutils import Quaternion


def channels(arm, features, mapping, basis):
    if features.get('schema') != 'ajian-fk-1':
        raise ValueError('Requires Ajian JSON features, not BVH features')
    if len(set(mapping.values())) != len(mapping):
        raise ValueError('Duplicate target')
    slots = {}
    for role, name in mapping.items():
        b = arm.pose.bones[name]
        if (name.startswith('DEF.') or b.constraints or any(b.lock_rotation)
                or (arm.animation_data and any(d.data_path.startswith(b.path_from_id()+'.')
                                               for d in arm.animation_data.drivers))):
            raise ValueError('Use a writable FK control: '+name)
        b.rotation_mode = 'QUATERNION'
        rest = (arm.matrix_world @ b.bone.matrix_local).to_3x3().normalized()
        slots[name] = features['names'].index(role), rest.inverted() @ basis
    return slots


def local_rotation(rows, index, t, change, loop=False):
    last = len(rows)-1
    t = t % last if loop else min(last, max(0., t))
    i = math.floor(t)
    def read(row):
        x, y, z, w = row['local_xyzw'][index]
        return Quaternion((w, x, y, z)).normalized()
    q = read(rows[i]).slerp(read(rows[min(i+1,last)]), t-i)
    return (change @ q.to_matrix() @ change.inverted()).to_quaternion()
