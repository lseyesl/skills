"""Run vendored Ajian in isolation and keep the source, diagnostic and FK data together."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from ajian_features import ENGINE, features
from movement.check import measure
from movement.export import bvh
from movement.format import read

REVISION = '094e335ac1611b89491a735a37c0c8d267dc2167'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    with path.open('x', encoding='utf8') as f:
        json.dump(obj, f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def run():
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--example')
    src.add_argument('--scene', type=Path)
    src.add_argument('--input', type=Path, help='Rebuild planted poses')
    src.add_argument('--track', type=Path, help='Use finished motion unchanged')
    src.add_argument('--list', action='store_true')
    src.add_argument('--viewer', type=Path)
    for flag, typ in [('seconds', float), ('speed', float), ('keys', int)]:
        p.add_argument('--'+flag, type=typ)
    p.add_argument('--bvh', action='store_true')
    p.add_argument('--output', type=Path, help='New project directory')
    a = p.parse_args()
    if a.viewer and a.viewer.resolve().is_relative_to(ENGINE.parents[1]):
        p.error('Write the viewer outside the skill')
    if a.viewer:
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder)/'kit'
            shutil.copytree(ENGINE, copy, ignore=shutil.ignore_patterns('local', '__pycache__', 'index.html'))
            subprocess.run([sys.executable, '-B', str(copy/'build_viewer.py')], check=True, timeout=120)
            with a.viewer.open('xb') as dest:
                dest.write((copy/'index.html').read_bytes())
        return
    cli = [sys.executable, '-B', str(ENGINE/'motion.py')]
    if a.list:
        subprocess.run(cli+['--list'], check=True, timeout=30)
        return
    if not a.output or a.output.resolve().is_relative_to(ENGINE.parents[1]):
        p.error('Use --output with a fresh project directory outside the skill')
    opts = {k: v for k, v in vars(a).items() if k in ('seconds','speed','keys') and v is not None}
    source = a.scene or a.input or a.track
    mode = 'scene' if a.scene else 'input' if a.input else 'track' if a.track else 'example'
    item = None
    if mode == 'example':
        item = next((e for e in read(ENGINE/'examples/index.json')
                     if a.example in (e['id'], str(e['number']), '%02d'%e['number'])), None)
        if not item:
            p.error('Unknown example, see --list')
    if a.track and opts:
        p.error('Finished tracks do not accept generation options')
    node = a.input or (a.scene and not any(e['kind']=='walk' for e in read(a.scene)['events']))
    if node and not shutil.which(os.environ.get('AJIAN_NODE','node')):
        p.error('Node.js is needed for planted reconstruction')
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    motion = out/'motion.json'
    if source:
        shutil.copyfile(source, out/'source.json')
    if a.track:
        shutil.copyfile(out/'source.json', motion)
    else:
        args = ['--'+mode, item['id'] if item else str(out/'source.json')]
        for k,v in opts.items():
            args += ['--'+k, str(v)]
        subprocess.run(cli+args+['--out',str(motion)], cwd=ENGINE, timeout=180, check=True)
    track = read(motion)
    data = features(track)
    check = measure(track)
    save(out/'features.json', data)
    save(out/'source-check.json', check)
    if a.bvh:
        bvh(out/'motion.bvh', track)
    result = dict(schema='ajian-motion-1', revision=REVISION, mode=mode, options=opts,
                  example=item and item['id'], number=item and item['number'],
                  controller=track.get('controller') if not a.track else 'import',
                  seconds=data['duration'], fps=data['fps'], samples=len(data['data']),
                  props=list(track.get('props',{})), alerts=len(check['found']),
                  review='required' if check['found'] else 'unreviewed',
                  engine={k:digest(ENGINE/k) for k in ('model/synthetic.json','rig.json')},
                  files={f.name:digest(f) for f in out.iterdir() if f.is_file()})
    save(out/'manifest.json',result)
    print(out/'manifest.json',result['review'],result['alerts'])


if __name__ == '__main__':
    run()
