#!/usr/bin/env python3
"""Runs one of the toolkit's scripts, or your own, with the right Blender and packages.
usage: run.sh script.py arguments...        (macOS, Linux, Git Bash)
       .\run.ps1 script.py arguments...     (Windows PowerShell)
The script is looked for in the current folder first, then next to this file.
Set DOLLKIT_BLENDER to use another Blender than the one found by setup, DOLLKIT_VERBOSE=1 to see everything Blender prints."""
import json, os, re, runpy, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
NOISE = re.compile(r'^\s*$|^Fra:|\| (Rendering|Sample|Mem)|^Blender \d|^Blender quit|^Read blend:|^Info:|INFO|^Saved: |Deprecat|^\d\d:\d\d\.\d+ +\S+ +\| ')

def inside(argv):
    """second half: we are in Blender's (or bpy's) Python now"""
    sys.path[:0] = [HERE]; import dollkit                                          # also adds the packages
    import bpy                                                                     # before everything else: the bpy package does not load once embreex has brought its own libraries
    if argv[0] == '--version':
        print('ready, Blender', bpy.app.version_string); return
    sys.argv = argv; sys.path.insert(0, os.path.dirname(os.path.abspath(argv[0]))); runpy.run_path(argv[0], run_name='__main__')

def outside(argv):
    from dollkit import HOME
    f = os.path.join(HOME, 'config.json')
    if not os.path.exists(f): print('dollkit is not set up yet: run setup.sh (macOS, Linux) or setup.ps1 (Windows) first'); return 1
    cfg = json.load(open(f, encoding='utf-8'))
    if not argv: print(__doc__); return 1
    if argv[0] != '--version':
        s = argv[0]
        if not os.path.isfile(s): s = os.path.join(HERE, argv[0])
        if not os.path.isfile(s): print('no such script:', argv[0]); return 1
        argv = [os.path.abspath(s)] + argv[1:]
    env = dict(os.environ, DOLLKIT_INSIDE='1', PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1', PYTHONDONTWRITEBYTECODE='1'); [env.pop(k, None) for k in ('PYTHONHOME', 'PYTHONPATH')]
    blender = os.environ.get('DOLLKIT_BLENDER') or cfg['blender']; me = os.path.abspath(__file__)
    cmd = [blender, '-b', '--factory-startup', '--disable-autoexec', '--python-use-system-env', '--python-exit-code', '1', '--python', me, '--', *argv] if blender else [cfg['python'], me, '--', *argv]
    p = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT); loud = os.environ.get('DOLLKIT_VERBOSE'); out = sys.stdout.buffer
    for line in p.stdout:
        if loud or not NOISE.search(line.decode('utf-8', 'replace')): out.write(line); out.flush()
    return p.wait()

if __name__ == '__main__':
    if os.environ.get('DOLLKIT_INSIDE'): inside(sys.argv[sys.argv.index('--') + 1:])
    else: sys.path.insert(0, HERE); sys.exit(outside(sys.argv[1:]))
