"""Optional FK target pass. Targets are independently authored world-space empties."""
import math
from mathutils import Vector


def solve(arm, mapping, plan, frame, scene):
    """Return measured residuals after preserving wrist/ankle attitude for each active chain."""
    import bpy
    bpy.context.view_layer.update()
    result = {}
    for task in plan:
        first, last = task['frames']
        if not first <= frame <= last:
            continue
        obj = scene.objects[task['target']]
        goal = arm.matrix_world.inverted() @ obj.matrix_world.translation
        side = task.get("side")
        kind = task['kind']
        if kind == 'gaze':
            eye = arm.pose.bones[task['bone']]
            axis = Vector(task['axis']).normalized()
            v = eye.matrix.to_3x3() @ axis
            wanted = goal-eye.head
            if min(v.length, wanted.length) < 1e-7:
                raise ValueError('Degenerate gaze')
            delta = v.rotation_difference(wanted)
            if delta.angle > math.radians(task.get('limit_deg', 35)):
                raise ValueError('Gaze unreachable, turn the head first')
            turn(eye, delta)
            result[task['id']] = math.degrees((eye.matrix.to_3x3() @ axis).angle(goal-eye.head))
            continue
        roles = {'grip': ('UpperArm','LowerArm','Hand'), 'plant': ('UpperLeg','LowerLeg','Foot')}[kind]
        a,b,c = [arm.pose.bones[mapping[side+k]] for k in roles]
        if b.parent != a or c.parent != b:
            raise ValueError('Analytic IK requires a direct upper/lower/end chain')
        end = c.matrix.to_quaternion()
        offset = end @ Vector(task.get('offset',[0,0,0]))
        g = goal-offset
        d = g-a.head
        u, v = (b.head-a.head).length, (c.head-b.head).length
        if not abs(u-v)+1e-6 < d.length < u+v:
            raise ValueError(f"Unreachable {task['id']} at {frame}")
        n = d.normalized()
        pole = arm.matrix_world.inverted() @ scene.objects[task['pole']].matrix_world.translation - a.head
        perp = pole - n*pole.dot(n)
        if perp.length < 1e-6:
            raise ValueError('Collinear pole')
        along = (u*u-v*v+d.length_squared)/(2*d.length)
        elbow = n*along + perp.normalized()*math.sqrt(max(0.,u*u-along*along))
        turn(a,(b.head-a.head).rotation_difference(elbow))
        turn(b,(c.head-b.head).rotation_difference(g-b.head))
        turn(c,end @ c.matrix.to_quaternion().inverted())
        result[task['id']] = (c.head + c.matrix.to_quaternion() @ Vector(task.get('offset',[0,0,0]))-goal).length
    return result


def turn(bone, delta):
    import bpy
    # Assign rotation only. Assigning the whole pose matrix also writes unkeyed
    # location and scale, which can accumulate across frames and spoil reload.
    current = bone.matrix.to_quaternion()
    q = bone.rotation_quaternion @ current.inverted() @ delta @ current
    bone.rotation_quaternion = q.normalized()
    bpy.context.view_layer.update()
