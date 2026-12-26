"""Reopen a project bake and measure mapped pose channels. Does not certify contact."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy


def digest(path):
    with path.open('rb') as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
        return h.hexdigest()


def reopen(path, name):
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()), use_scripts=False)
    rig = bpy.context.scene.objects[name]
    if rig.type != 'ARMATURE':
        raise ValueError('Armature required')
    return rig


def rest(rig):
    return {b.name: (b.parent.name if b.parent else None, tuple(b.tail_local),
                     tuple(x for row in b.matrix_local for x in row)) for b in rig.data.bones}


def main():
    parser = argparse.ArgumentParser()
    for key in ('host', 'source', 'map', 'output', 'receipt'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--armature', required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    mapping = json.loads(args.map.read_text())
    if (not isinstance(mapping, dict) or not mapping or
            not all(isinstance(v, str) and v.strip() for v in (*mapping, *mapping.values()))):
        raise ValueError('Map roles to actual bones')
    if not args.source.stat().st_size or args.host.samefile(args.output):
        raise ValueError('Need source, original host and separate baked file')
    original = rest(reopen(args.host, args.armature))
    rig = reopen(args.output, args.armature)
    if rest(rig) != original or not rig.animation_data or not rig.animation_data.action:
        raise ValueError('Changed skeleton or missing active Action')
    action = rig.animation_data.action
    scene = bpy.context.scene
    start, end = scene.frame_start, scene.frame_end
    if start >= end or action.frame_range[0] > start or action.frame_range[1] < end:
        raise ValueError('Action must cover the scene interval')
    peak = dict.fromkeys(mapping, 0.0)
    for frame in range(start, end + 1):
        scene.frame_set(frame)
        obj = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        current = {role: tuple(x for row in obj.pose.bones[name].matrix for x in row)
                   for role, name in mapping.items()}
        if frame == start:
            first = current
        for role, values in current.items():
            if not all(map(math.isfinite, values)):
                raise ValueError('Nonfinite pose at frame ' + str(frame))
            peak[role] = max(peak[role], max(abs(x-y) for x, y in zip(values, first[role])))
    if max(peak.values()) <= 1e-7:
        raise ValueError('Mapped bones never move')
    result = dict(schema='project-bake-1', armature=rig.name, action=action.name,
                  mapping=mapping, channel_readback=True, samples=end-start+1,
                  frames=[start, end], peak_matrix_delta=peak,
                  host_sha256=digest(args.host), source_sha256=digest(args.source),
                  output_sha256=digest(args.output))
    with args.receipt.open('x') as f:
        json.dump(result, f, indent=2, allow_nan=False)


if __name__ == '__main__':
    main()
