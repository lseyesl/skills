"""Read an evaluated Blender scene. No embedded scripts or changes to the source file."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contact_track import audit, number, reject_duplicate_keys


def schedule(spec):
    first, last = spec['frames']
    sub = spec.get('substeps', 1)
    if any(type(v) is not int for v in (first, last, sub)) or first > last or not 1 <= sub <= 64:
        raise ValueError('Expected inclusive integer frames and 1..64 substeps')
    return [i / sub for i in range(first * sub, last * sub + 1)]


def verify(track, spec):
    report = audit(track)
    wanted = schedule(spec)
    if spec.get('require_clearance', True) and report['coverage']['clearance_samples'] != len(wanted):
        report['status'] = 'NOT_OBSERVED' if not report['findings'] else 'REVISE'
    if 'fps' in spec and not math.isclose(spec['fps'], track['fps'], abs_tol=1e-6):
        raise ValueError('Frame rate differs from plan')
    seen = [s['frame'] for s in track['samples'] if s['active'] and s['contact_id'] == spec['id']]
    report['missing'] = sorted(set(wanted) - set(seen))
    if seen != wanted or len(seen) != len(track['samples']):
        report['status'] = 'NOT_OBSERVED' if not report['findings'] else 'REVISE'
    return report


def evaluate(t):
    import bpy
    bpy.context.scene.frame_set(math.floor(t), subframe=t % 1)
    return bpy.context.evaluated_depsgraph_get()


def contact(scene, spec):
    import bpy
    from mathutils import Vector
    scale = scene.unit_settings.scale_length
    rows = []
    for t in schedule(spec):
        graph = evaluate(t)
        target = bpy.data.objects[spec['plane']].evaluated_get(graph)
        obj = bpy.data.objects[spec['mesh']].evaluated_get(graph)
        if target == obj:
            raise ValueError('Independent target required')
        anchor = target.matrix_world.translation
        n = (target.matrix_world.to_3x3().inverted().transposed() @ Vector((0, 0, 1))).normalized()
        mesh = obj.to_mesh()
        try:
            v = spec['vertex']
            if type(v) is not int or not 0 <= v < len(mesh.vertices):
                raise ValueError('Invalid evaluated vertex')
            point = obj.matrix_world @ mesh.vertices[v].co
            normal = obj.matrix_world.to_3x3().inverted().transposed() @ mesh.vertices[v].normal
            distance = min((obj.matrix_world @ x.co - anchor).dot(n) for x in mesh.vertices)
            rows.append(dict(frame=t, active=True, contact_id=spec['id'], point=list(point * scale),
                             anchor=list(anchor * scale), normal=list(normal), expected_normal=list(-n),
                             min_clearance=distance * scale))
        finally:
            obj.to_mesh_clear()
    track = dict(schema_version=1, units='m', fps=scene.render.fps / scene.render.fps_base,
                 require_clearance=True, samples=rows, position_tolerance=spec['distance_m'],
                 penetration_tolerance=spec['penetration_m'], angle_tolerance_degrees=spec['degrees'])
    return verify(track, spec)


def control(scene, spec):
    """Measure actual output bone, relative to moving support if supplied."""
    import bpy
    order = schedule(spec)
    if len(order) < 2 or spec['mode'] not in ('lock', 'step', 'match'):
        raise ValueError('Expected lock, step or match with multiple samples')
    positions = []
    for t in order:
        deps = evaluate(t)
        arm = bpy.data.objects[spec['armature']].evaluated_get(deps)
        mat = arm.matrix_world @ arm.pose.bones[spec['bone']].matrix
        if spec.get('support'):
            platform = bpy.data.objects[spec['support']].evaluated_get(deps)
            mat = platform.matrix_world.normalized().inverted() @ mat
        positions.append((mat.translation.copy(), mat.to_quaternion()))
    limit = number(spec['distance_m'], 'distance_m', minimum=0)
    angle = number(spec['degrees'], 'degrees', minimum=0, maximum=180)
    indices = [len(order)-1] if spec['mode'] == 'match' else range(1, len(order))
    rows = []
    for i in indices:
        a, q = positions[i-1 if spec['mode'] == 'step' else 0]
        b, r = positions[i]
        dist = (b-a).length * scene.unit_settings.scale_length
        deg = math.degrees(2 * math.acos(min(1, abs(q.dot(r)))))
        rows.append(dict(frame=order[i], distance_m=dist, degrees=deg, failed=dist > limit or deg > angle))
    return dict(status='REVISE' if any(r['failed'] for r in rows) else 'PASS', measures=rows)


def run(scene, plan):
    checks = {}
    start, fraction = scene.frame_current, scene.frame_subframe
    try:
        for spec in plan['checks']:
            key = spec['id']
            if not isinstance(key, str) or not key.strip() or key in checks:
                raise ValueError('Missing or duplicate check ID')
            if not scene.frame_start <= spec['frames'][0] <= spec['frames'][1] <= scene.frame_end:
                raise ValueError('Outside scene range')
            if spec['kind'] == 'layers':
                from layer_checks import check_layers
                checks[key] = check_layers(scene, spec, schedule(spec), evaluate)
                continue
            checks[key] = {'contact': contact, 'control': control}[spec['kind']](scene, spec)
    finally:
        scene.frame_set(start, subframe=fraction)
    if not checks:
        raise ValueError('Empty checks')
    return dict(checks=checks, visual_review='pending',
                status='PASS' if all(c['status'] == 'PASS' for c in checks.values()) else 'REVISE')


def bind_inputs(scene, path, plan_bytes, plan, result):
    """Bind optional production reports without changing ordinary standalone checks."""
    if path:
        digest = hashlib.sha256()
        with open(path, 'rb') as fp:
            for block in iter(lambda: fp.read(1048576), b''):
                digest.update(block)
        result.update(scene_sha256=digest.hexdigest(),
                      plan_sha256=hashlib.sha256(plan_bytes).hexdigest(),
                      source_fps=scene.render.fps / scene.render.fps_base)
    if 'character' not in plan:
        return
    info = plan['character']
    if not isinstance(info, dict) or not re.fullmatch('[0-9a-f]{64}', str(info.get('model_sha256'))):
        raise ValueError('Expected a locked model SHA-256')
    for key in ('run_id', 'shot_id', 'model_sha256'):
        if not isinstance(info.get(key), str) or not info[key].strip():
            raise ValueError('Missing character binding: ' + key)
    if not path:
        raise ValueError('Save and reopen the shot before recording its identity')
    result.update(character=info)


if __name__ == '__main__':
    import bpy
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    plan_bytes = args.plan.read_bytes()
    plan = json.loads(plan_bytes.decode('utf-8-sig'), object_pairs_hook=reject_duplicate_keys)
    result = run(bpy.context.scene, plan)
    bind_inputs(bpy.context.scene, bpy.data.filepath, plan_bytes, plan, result)
    payload = json.dumps(result, allow_nan=False, indent=2)
    with args.report.open('x', encoding='utf8') as fp:
        fp.write(payload)
    if result['status'] != 'PASS':
        raise RuntimeError('Review findings in ' + str(args.report))
