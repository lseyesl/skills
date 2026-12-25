"""Build relative bind-pose targets using the official GNM V4 OpenXR basis."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

import numpy as np

# google/gnm-v4/v4_0/checksums.sha256
OPENXR_SHA = '92b12b276fa9612c529ff58ff68847691ba31ec3551f498f8f7e32a5dc544229'


def blend(names, basis, recipes):
    if not recipes:
        raise ValueError('No expressions requested')
    indices = {str(name): i for i, name in enumerate(names)}
    values = []
    for name, recipe in recipes.items():
        if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{0,62}', name) or name.lower() == 'basis':
            raise ValueError(f'Invalid key name: {name}')
        delta = np.zeros_like(basis[0])
        for channel, amount in recipe.items():
            if channel not in indices or not 0 <= amount <= 1:
                raise ValueError(f'Invalid channel or weight: {channel}')
            delta += amount * basis[indices[channel]]
        if not np.isfinite(delta).all() or not np.any(delta):
            raise ValueError(f'Empty or invalid key: {name}')
        values.append(delta)
    return np.stack(values)


def generate(weights, neutral=None, recipes=None):
    if sha256(Path(weights).read_bytes()).hexdigest() != OPENXR_SHA:
        raise ValueError('Expected official GNM v4_0/gnm_openxr_head.npz')
    with np.load(weights, allow_pickle=False) as w:
        names = w['expression_names']
        if recipes is None:
            recipes = {str(k): {str(k): 1.0} for k in names}
        vertices = w['template_vertex_positions']
        if neutral:
            with np.load(neutral, allow_pickle=False) as candidate:
                v = candidate['vertices']
                if (v.shape != vertices.shape or not np.isfinite(v).all()
                        or not np.array_equal(candidate['quads'], w['quads'])):
                    raise ValueError('Expected native V4 neutral vertices and matching quad order')
                vertices = v.astype('f')
        # GNM vertex_positions_bind_pose adds independent linear identity and
        # expression deltas. HEAD and OPENXR_HEAD share topology, not identity dimensions.
        return dict(vertices=vertices, quads=w['quads'], uv=w['quad_uvs'],
                    names=np.array(list(recipes)), recipes=json.dumps(recipes),
                    deltas=blend(names, w['expression_basis'], recipes),
                    group_names=w['vertex_group_names'], groups=w['vertex_groups'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('weights', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--neutral', type=Path)
    parser.add_argument('--recipes', type=Path)
    args = parser.parse_args()
    result = generate(args.weights, args.neutral,
                      json.loads(args.recipes.read_text()) if args.recipes else None)
    with args.output.open('xb') as stream:
        np.savez_compressed(stream, **result)
    print(len(result['names']), 'keys', len(result['vertices']), 'vertices')
