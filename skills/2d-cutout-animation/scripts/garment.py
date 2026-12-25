"""Cutout wardrobe planning and checks on the renderer's evaluated frames."""
import math
from PIL import ImageChops
from puppet_core import apply, draw_parts, number, pair, pose_transforms, require
from puppet import transform_part

LAYERS = {
    'short_sleeve': ('上衣', '左右袖口'),
    'long_sleeve': ('上臂袖', '前臂袖', '袖口'),
    'wide_sleeve': ('上臂袖', '前臂袖', '垂袖', '袖口'),
    'short_skirt': ('后裙', '前裙'),
    'long_skirt': ('后裙', '左右侧裙', '前裙'),
    'pleats': ('裙腰', '主体裙片', '活动褶片'),
    'cloak': ('领口', '主体', '左右下摆'),
    'scarf': ('围领', '前后飘带'),
    'hanfu': ('内衬', '交领', '外衣', '腰封', '袖片', '裙片'),
}


def plan(items):
    require(isinstance(items, list), 'garments must be a list')
    out = {}
    for item in items:
        kind = item['kind']
        require(kind in LAYERS and kind not in out and isinstance(item['split'], bool),
                'unknown/duplicate garment or missing split decision')
        out[kind] = list(LAYERS[kind]) if item['split'] else ['整体随动']
    return out


def follow(frames, spec, nodes):
    """Bake delayed angular drag, with damping and an optional periodic boundary."""
    src, dst = spec['driver'], spec['target']
    require(src in nodes and dst in nodes and src != dst, 'invalid driver/target')
    delay, gain, limit = spec['delay'], spec['gain'], spec['limit']
    loop = spec.get('loop', False)
    require(type(delay) is int and 0 < delay < len(frames) and number(gain)
            and number(limit) and limit > 0 and isinstance(loop, bool), 'invalid follow parameters')
    angles = [p['angles'].get(src, 0) for p in frames]
    delta = [max(-limit, min(limit, gain * (angles[i-delay if loop else max(0, i-delay)] - a)))
             for i, a in enumerate(angles)]
    x = v = 0.
    for _ in range(80 // len(frames) + 1 if loop else 0):
        for goal in delta:
            v = .6*v + .35*(goal-x)
            x += v
    # Start at rest for one-shots. Loops start from the warmed boundary.
    for p, goal in zip(frames, delta):
        v = .6*v + .35*(goal-x)
        x += v
        p['angles'][dst] = p['angles'].get(dst, 0) + max(-limit, min(limit, x))


def inspect_clip(data, textures, frames, rules, issues):
    nodes = {n['id'] for n in data['nodes']}
    parts = {p['id']: p for p in data['parts']}
    checks = rules.get('checks', [])
    for check in checks:
        span = check['frames']
        require(pair(span, True) and frames[0]['frame'] <= span[0] <= span[1] <= frames[-1]['frame'],
                'check outside clip')
        kind = check['kind']
        if kind == 'plant':
            require(check['node'] in nodes and pair(check['point']) and pair(check.get('step', [0, 0]))
                    and number(check['tolerance']) and check['tolerance'] >= 0 and span[0] < span[1],
                    'invalid support interval')
        else:
            require(kind in ('order', 'seam', 'clear') and isinstance(check['parts'], list)
                    and len(check['parts']) == 2 and all(k in parts for k in check['parts'])
                    and len(set(check['parts'])) == 2, 'invalid part pair')
            if kind != 'order':
                require(type(check['pixels']) is int and check['pixels'] >= (kind == 'seam'),
                        'invalid overlap threshold')

    origins = {}
    for pose in frames:
        f = pose['frame']
        matrices = pose_transforms(data, pose)
        visible = [p['id'] for p in draw_parts(data, pose)]
        masks = {}

        def mask(key):
            if key not in masks:
                p = parts[key]
                alpha = textures[key].getchannel('A')
                masks[key] = transform_part(alpha, p, matrices[p['node']], tuple(data['source_size'])).point(
                    lambda a: 255 if a >= 128 else 0)
            return masks[key]

        for i, check in enumerate(checks):
            start, end = check['frames']
            if not start <= f <= end:
                continue
            kind = check['kind']
            label = f"{rules['id']} frame {f} check {i} {kind}"
            if kind == 'plant':
                node = check['node']
                if not any(parts[k]['node'] == node for k in visible):
                    issues.append(f'{label}: missing {node}')
                    continue
                pos = apply(matrices[node], check['point'])
                world = [x + (f-start)*v for x, v in zip(pos, check.get('step', [0, 0]))]
                error = math.dist(world, origins.setdefault(i, world))
                if error > check['tolerance']:
                    issues.append(f'{label}: {node} drift {error:.2f}px')
                continue
            a, b = check['parts']
            if a not in visible or b not in visible:
                issues.append(f'{label}: missing {a} or {b}')
            elif kind == 'order':
                if visible.index(a) > visible.index(b):
                    issues.append(f'{label}: expected {a} behind {b}')
            else:
                overlap = ImageChops.multiply(mask(a), mask(b)).histogram()[255]
                if (overlap < check['pixels'] if kind == 'seam' else overlap > check['pixels']):
                    issues.append(f'{label}: {a}/{b} overlap {overlap}px')
