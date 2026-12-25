#!/usr/bin/env python3
"""Installs what the toolkit needs.  setup.sh and setup.ps1 call this file; it runs with any Python 3.10 or newer.

usage: python bootstrap.py [--blender /path/to/blender] [--use-bpy]
Two ways to get Blender's modelling functions, tried in this order:
  1. a Blender that is already installed (4.2 or newer).  Give its path, set DOLLKIT_BLENDER, or let this file look in the usual places
  2. --use-bpy, or no Blender found: the 'bpy' package from PyPI.  It only exists for one Python version per release
Packages go to DOLLKIT_HOME (default ~/.cache/dollkit), not into Blender and not into your system Python."""
import argparse, glob, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from dollkit import HOME

NEED = ['numpy', 'scipy', 'opencv-python-headless', 'trimesh']
CONFIG = os.path.join(HOME, 'config.json')

def blender_places():
    """where Blender usually is, newest version first"""
    out = [os.environ.get('DOLLKIT_BLENDER'), shutil.which('blender')]
    if os.name == 'nt':
        for v in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
            r = os.environ.get(v)
            if r: out += _newest(glob.glob(os.path.join(r, 'Blender Foundation', 'Blender*', 'blender.exe'))) + glob.glob(os.path.join(r, 'Steam', 'steamapps', 'common', 'Blender', 'blender.exe'))
    elif sys.platform == 'darwin':
        out += _newest(glob.glob('/Applications/Blender*.app/Contents/MacOS/Blender') + glob.glob(os.path.expanduser('~/Applications/Blender*.app/Contents/MacOS/Blender')))
    else:
        out += ['/snap/bin/blender'] + _newest(glob.glob('/opt/blender*/blender') + glob.glob(os.path.expanduser('~/blender*/blender')) + glob.glob(os.path.expanduser('~/.local/share/Steam/steamapps/common/Blender/blender')))
    return [p for p in out if p and os.path.isfile(p)]

def _newest(paths): return sorted(paths, key=lambda p: [int(x) for x in re.findall(r'\d+', p)], reverse=True)

def ask_blender(exe):
    """version of a Blender and the Python that belongs to it"""
    code = "import bpy,sys,json;print('DOLLKIT'+json.dumps(dict(v=list(bpy.app.version),py=list(sys.version_info[:2]),prefix=sys.prefix)))"
    r = subprocess.run([exe, '-b', '--factory-startup', '--python-expr', code], capture_output=True, text=True, encoding='utf-8', errors='replace')
    m = re.search(r'DOLLKIT(\{.*\})', r.stdout)
    if not m: raise SystemExit(f'this does not answer like Blender: {exe}\n{r.stdout[-300:]}{r.stderr[-300:]}')
    q = json.loads(m[1]); a, b = q['py']
    for p in ('bin/python.exe', 'python.exe', f'bin/python{a}.{b}', 'bin/python3', 'bin/python'):
        p = os.path.join(q['prefix'], *p.split('/'))
        if os.path.isfile(p): return q['v'], (a, b), p
    raise SystemExit(f"Blender uses Python {a}.{b}, but no python program was found in {q['prefix']}. Try --use-bpy")

def pip(python, target, *what):
    os.makedirs(target, exist_ok=True); env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME')}
    print('installing', ' '.join(what), '->', target, flush=True)
    return subprocess.run([python, '-m', 'pip', 'install', '--target', target, '--upgrade', '--prefer-binary', '--disable-pip-version-check', '--no-warn-script-location', '-q', *what], env=env).returncode == 0

def has(python, target, module):
    env = dict(os.environ, PYTHONPATH=target); env.pop('PYTHONHOME', None)
    return subprocess.run([python, '-c', f'import {module}'], env=env, capture_output=True).returncode == 0

def main():
    p = argparse.ArgumentParser(description='install dollkit'); p.add_argument('--blender', help='path of the blender program'); p.add_argument('--use-bpy', action='store_true', help='use the bpy package even if Blender is installed'); a = p.parse_args()
    os.makedirs(HOME, exist_ok=True)
    if a.blender and os.path.isdir(a.blender):
        a.blender = next((q for q in (os.path.join(a.blender, n) for n in ('blender.exe', 'blender', 'Contents/MacOS/Blender')) if os.path.isfile(q)), a.blender)
    if a.blender and not os.path.isfile(a.blender): raise SystemExit(f'no such file: {a.blender}')
    exe = None if a.use_bpy else a.blender or next(iter(blender_places()), None)
    if exe:
        exe = os.path.abspath(exe); version, py, python = ask_blender(exe); print('Blender', '.'.join(map(str, version)), 'at', exe)
        if tuple(version[:2]) < (4, 2): raise SystemExit('Blender 4.2 or newer is needed')
    else:
        python, py = sys.executable, sys.version_info[:2]; print('no Blender: using the bpy package with', python)
    target = os.path.join(HOME, 'pkgs', 'py%d%d' % tuple(py))
    todo = [w for w, m in zip(NEED, ('numpy', 'scipy', 'cv2', 'trimesh')) if not has(python, target, m)]
    if todo and not pip(python, target, *NEED): raise SystemExit('pip failed, see above')
    if not has(python, target, 'embreex') and not pip(python, target, 'embreex'): print('embreex is not available here: shading will be slower, everything else is the same')
    if not exe and not has(python, target, 'bpy') and not pip(python, target, 'bpy'):
        raise SystemExit(f'There is no bpy package for Python {py[0]}.{py[1]} on this system. Install Blender (https://www.blender.org/download/) and run setup again.')
    json.dump(dict(blender=exe, python=python), open(CONFIG, 'w', encoding='utf-8'), indent=1)
    with open(os.path.join(HOME, 'python.txt'), 'w', encoding='utf-8') as f: f.write(python)                          # run.sh and run.ps1 read this
    env = dict(os.environ, PYTHONPATH=target); env.pop('PYTHONHOME', None)
    test = [python, '-c', f'import sys; sys.path.insert(0, {HERE!r}); from dollkit import cloth, atlas; print("C helpers ready")']
    r = subprocess.run(test, env=env, capture_output=True, text=True, errors='replace')
    if r.returncode and not has(python, target, 'ziglang'):
        print('no usable gcc, clang or cl: fetching the ziglang package instead (about 100 MB)', flush=True); pip(python, target, 'ziglang'); r = subprocess.run(test, env=env, capture_output=True, text=True, errors='replace')
    if r.returncode: raise SystemExit(r.stderr[-1500:])
    print(r.stdout.strip()); print('everything is in', HOME, '- delete that folder to uninstall', flush=True)
    if subprocess.run([python, os.path.join(HERE, 'run.py'), '--version'], env=env).returncode: raise SystemExit('Blender did not start')

if __name__ == '__main__': main()
