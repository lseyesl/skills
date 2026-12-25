"""dollkit: build an editable, modular 3D character (or a prop) from a turnaround drawing."""
import ctypes, glob, hashlib, os, platform, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# Everything that is downloaded, compiled or simulated goes here, never into the skill folder.  Delete the folder to start over.
HOME = os.path.abspath(os.path.expanduser(os.environ.get('DOLLKIT_HOME') or os.path.join('~', '.cache', 'dollkit')))
CACHE = os.environ.get('DOLLKIT_CACHE') or os.path.join(HOME, 'build')
PKGS = os.path.join(HOME, 'pkgs', 'py%d%d' % sys.version_info[:2])
if os.path.isdir(PKGS) and PKGS not in sys.path:
    sys.path.insert(0, PKGS)

EXT = '.dll' if os.name == 'nt' else '.dylib' if sys.platform == 'darwin' else '.so'


def _compilers():
    """(label, command) for every C compiler worth trying; the source is always 'src.c' in the current folder"""
    gnu = lambda exe: [exe, '-O3', '-shared', '-fPIC', '-o', 'out' + EXT, 'src.c', '-lm']
    if os.name == 'nt':
        gnu = lambda exe: [exe, '-O3', '-shared', '-o', 'out' + EXT, 'src.c']
    if os.environ.get('CC'):
        yield os.environ['CC'], gnu(os.environ['CC'])
    for exe in ('gcc', 'clang'):
        if shutil.which(exe):
            yield exe, gnu(shutil.which(exe))
    if shutil.which('cl'):
        yield 'cl', [shutil.which('cl'), '/nologo', '/O2', '/LD', 'src.c', '/Fe:out' + EXT]
    zig = [shutil.which('zig')] if shutil.which('zig') else []
    try:
        import ziglang
        zig += glob.glob(os.path.join(os.path.dirname(ziglang.__file__), 'zig.exe' if os.name == 'nt' else 'zig'))
    except ImportError:
        pass
    for exe in zig:
        yield 'zig', [exe, 'cc', '-O3', '-s', '-shared', '-o', 'out' + EXT, 'src.c'] + ([] if os.name == 'nt' else ['-fPIC', '-lm'])


def clib(name):
    """compile <name>.c on first use and load it.  The file name carries a hash, so an edited source is compiled again"""
    src = open(os.path.join(HERE, name + '.c'), 'rb').read()
    tag = hashlib.md5(src).hexdigest()[:10]
    lib = os.path.join(CACHE, f'{name}-{platform.machine().lower()}-{tag}{EXT}')
    if os.path.exists(lib):
        return ctypes.CDLL(lib)
    os.makedirs(CACHE, exist_ok=True)
    work = os.path.join(CACHE, f'cc-{name}-{os.getpid()}')             # plain relative names in there: some compilers trip over spaces or non-English folders
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=os.path.join(HOME, 'zig'), ZIG_LOCAL_CACHE_DIR=os.path.join(HOME, 'zig'))
    said = []
    for label, cmd in _compilers():
        shutil.rmtree(work, ignore_errors=True); os.makedirs(work)
        with open(os.path.join(work, 'src.c'), 'wb') as f:
            f.write(src)
        try:
            r = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, errors='replace')
            if r.returncode:
                raise OSError((r.stderr or r.stdout).strip()[-400:])
            os.replace(os.path.join(work, 'out' + EXT), lib)
            out = ctypes.CDLL(lib)
            shutil.rmtree(work, ignore_errors=True)
            return out
        except OSError as e:                                            # did not compile, or was built for another architecture: try the next one
            said.append(f'{label}: {e}')
            if os.path.exists(lib):
                try: os.remove(lib)
                except OSError: pass
    shutil.rmtree(work, ignore_errors=True)
    raise RuntimeError('no working C compiler (looked for gcc, clang, cl and the ziglang package). Run setup.sh or setup.ps1 again.\n' + '\n'.join(said))
