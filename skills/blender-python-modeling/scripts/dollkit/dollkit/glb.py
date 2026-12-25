"""read, pose and rewrite GLB files with nothing but numpy"""
import json, os, struct
import numpy as np

TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
CODES = {v: k for k, v in TYPES.items()}
WIDTH = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4, MAT4=16)
SCALE = {np.int8: 127., np.uint8: 255., np.int16: 32767., np.uint16: 65535.}
PATHS = {'translation': 0, 'rotation': 1, 'scale': 2}

# ---------------------------------------------------------------- quaternions x, y, z, w (whole arrays at once)
def qmul(a, b):
    ax, ay, az, aw = np.moveaxis(np.asarray(a, float), -1, 0); bx, by, bz, bw = np.moveaxis(np.asarray(b, float), -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)
def qinv(a): return np.asarray(a, float) * [-1, -1, -1, 1]
def qrot(q, v): q = np.asarray(q, float); t = 2 * np.cross(q[..., :3], v); return v + q[..., 3:] * t + np.cross(q[..., :3], t)
def qaxis(axis, angle): angle = np.asarray(angle, float); return np.concatenate([np.sin(angle / 2)[..., None] * axis, np.cos(angle / 2)[..., None]], -1)
def matrix(t, q, s):
    x, y, z, w = np.moveaxis(q, -1, 0); M = np.zeros(q.shape[:-1] + (4, 4)); M[..., 3, 3] = 1
    R = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1).reshape(q.shape[:-1] + (3, 3))
    M[..., :3, :3] = R * s[..., None, :]; M[..., :3, 3] = t; return M

def quat(R):
    """rotation matrices [n, 3, 3] -> quaternions, neighbours never on opposite signs"""
    q = np.stack([np.linalg.eigh(np.array([[r[0, 0] - r[1, 1] - r[2, 2], 0, 0, 0], [r[0, 1] + r[1, 0], r[1, 1] - r[0, 0] - r[2, 2], 0, 0], [r[0, 2] + r[2, 0], r[1, 2] + r[2, 1], r[2, 2] - r[0, 0] - r[1, 1], 0], [r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1], np.trace(r)]]))[1][:, -1] for r in R])
    return q * np.r_[1., np.cumprod(np.where((q[1:] * q[:-1]).sum(1) < 0, -1., 1.))][:, None]

class Glb:
    def __init__(s, path):
        b = open(path, 'rb').read()
        if b[:4] != b'glTF': raise ValueError(f'not a GLB file: {path}')
        n = struct.unpack_from('<I', b, 12)[0]; s.path = path; s.j = json.loads(b[20:20 + n]); s.b = b[28 + n:]
        for e in ('EXT_meshopt_compression', 'KHR_draco_mesh_compression'):
            if e in s.j.get('extensionsRequired', []): raise ValueError(f'{path} is compressed ({e}); use the file from before compression')
        N = s.nodes = s.j.get('nodes', []); s.names = [q.get('name', str(i)) for i, q in enumerate(N)]; s.parent = {c: i for i, q in enumerate(N) for c in q.get('children', [])}; s.order = []; todo = [i for i in range(len(N)) if i not in s.parent]
        while todo: i = todo.pop(); s.order.append(i); todo += N[i].get('children', [])
        s.rest = [s._local(q) for q in N]; s.anims = s.j.get('animations', []); s.new = {}
    @staticmethod
    def _local(q):
        if 'matrix' not in q: return tuple(np.array(q.get(k, d), float) for k, d in (('translation', (0, 0, 0)), ('rotation', (0, 0, 0, 1)), ('scale', (1, 1, 1))))
        M = np.array(q['matrix'], float).reshape(4, 4).T; k = np.linalg.norm(M[:3, :3], axis=0); R = M[:3, :3] / k; K = np.array([[R[0, 0] - R[1, 1] - R[2, 2], 0, 0, 0], [R[0, 1] + R[1, 0], R[1, 1] - R[0, 0] - R[2, 2], 0, 0], [R[0, 2] + R[2, 0], R[1, 2] + R[2, 1], R[2, 2] - R[0, 0] - R[1, 1], 0], [R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1], np.trace(R)]]) / 3
        return M[:3, 3], np.linalg.eigh(K)[1][:, -1], k
    def _raw(s, view, offset, count, width, T):
        v = s.j['bufferViews'][view]; size = np.dtype(T).itemsize * width; step = v.get('byteStride') or size; o = v.get('byteOffset', 0) + offset
        if step == size: return np.frombuffer(s.b, T, count * width, o).reshape(count, width)
        return np.stack([np.frombuffer(s.b, T, width, o + step * k) for k in range(count)])
    def get(s, i, raw=False):
        """accessor i as an array (normalised integers become -1..1 unless raw)"""
        if i in s.new: x = s.new[i]
        else:
            a = s.j['accessors'][i]; T, w = TYPES[a['componentType']], WIDTH[a['type']]; x = s._raw(a['bufferView'], a.get('byteOffset', 0), a['count'], w, T) if 'bufferView' in a else np.zeros((a['count'], w), T)
            if 'sparse' in a: q = a['sparse']; k = s._raw(q['indices']['bufferView'], q['indices'].get('byteOffset', 0), q['count'], 1, TYPES[q['indices']['componentType']])[:, 0]; x = x.copy(); x[k] = s._raw(q['values']['bufferView'], q['values'].get('byteOffset', 0), q['count'], w, T)
        return x if raw or not s.j['accessors'][i].get('normalized') else x / SCALE[x.dtype.type]
    def put(s, x, kind, **more):
        """add an accessor, returns its number"""
        x = np.ascontiguousarray(x); a = dict(componentType=CODES[x.dtype.type], count=len(x), type=kind, **more); s.j['accessors'].append(a); i = len(s.j['accessors']) - 1; s.new[i] = x.reshape(len(x), -1); return i
    def primitives(s):
        for q in s.nodes:
            if 'mesh' in q:
                for p in s.j['meshes'][q['mesh']]['primitives']: yield q, s.j['meshes'][q['mesh']].get('name', '?'), p
    # ---------------------------------------------------------------- motion
    def seconds(s, a): return max(float(s.get(q['input']).max()) for q in a['samplers'])
    def track(s, a, t):
        """local translation, rotation, scale of every node of animation a at the times t: [node][0..2][time]"""
        t = np.atleast_1d(np.asarray(t, float)); L = [[np.repeat(x[None], len(t), 0) for x in r] for r in s.rest]
        for c in a['channels']:
            k = PATHS.get(c['target']['path'])
            if k is None or 'node' not in c['target']: continue
            q = a['samplers'][c['sampler']]; ti = s.get(q['input']).ravel().astype(float); v = s.get(q['output']).astype(float); how = q.get('interpolation', 'LINEAR')
            if how == 'CUBICSPLINE': raise ValueError('cubic key frames: export with sampled (linear) key frames instead')
            i = np.clip(np.searchsorted(ti, t, 'right') - 1, 0, len(ti) - 1); j = np.minimum(i + 1, len(ti) - 1); u = np.clip((t - ti[i]) / np.maximum(ti[j] - ti[i], 1e-9), 0, 1)[:, None] * (how != 'STEP'); x, y = v[i], v[j]
            if k == 1: y = np.where(((x * y).sum(1) < 0)[:, None], -y, y); z = x * (1 - u) + y * u; z = z / np.linalg.norm(z, axis=1, keepdims=True)
            else: z = x * (1 - u) + y * u
            L[c['target']['node']][k] = z
        return L
    def world(s, L):
        """local tracks -> [node] 4x4 matrices over time"""
        M = [None] * len(s.nodes)
        for i in s.order: m = matrix(*L[i]); M[i] = M[s.parent[i]] @ m if i in s.parent else m
        return M
    def retrack(s, a, t, new):
        """replace tracks of animation a.  new: {(node, 'rotation' or 'translation'): one row per time in t}"""
        a['channels'] = [c for c in a['channels'] if (c['target'].get('node'), c['target']['path']) not in new]; ti = s.put(np.asarray(t, np.float32)[:, None], 'SCALAR', min=[float(t[0])], max=[float(t[-1])])
        for (node, path), v in new.items():
            if path == 'rotation': v = v / np.linalg.norm(v, axis=1, keepdims=True); v = v * np.r_[1., np.cumprod(np.where((v[1:] * v[:-1]).sum(1) < 0, -1., 1.))][:, None]
            a['samplers'].append(dict(input=ti, output=s.put(v.astype(np.float32), 'VEC4' if path == 'rotation' else 'VEC3'), interpolation='LINEAR')); a['channels'].append(dict(sampler=len(a['samplers']) - 1, target=dict(node=node, path=path)))
        used = sorted({c['sampler'] for c in a['channels']}); a['samplers'] = [a['samplers'][i] for i in used]
        for c in a['channels']: c['sampler'] = used.index(c['sampler'])
    # ---------------------------------------------------------------- write
    def save(s, path):
        """writes only what is still used; the file is replaced in one step"""
        J = s.j; used = []
        for m in J.get('meshes', []):
            for p in m['primitives']: used += [*p['attributes'].values(), *([p['indices']] if 'indices' in p else []), *[v for q in p.get('targets', []) for v in q.values()]]
        used += [q['inverseBindMatrices'] for q in J.get('skins', []) if 'inverseBindMatrices' in q] + [q[k] for a in J.get('animations', []) for q in a['samplers'] for k in ('input', 'output')]
        used = sorted(set(used)); A = {o: n for n, o in enumerate(used)}; B = bytearray(); views = []; copied = {}
        def view(data, old=None):
            while len(B) % 4: B.append(0)
            v = {k: q for k, q in (old or {}).items() if k not in ('byteOffset', 'byteLength', 'buffer')}; v.update(buffer=0, byteOffset=len(B), byteLength=len(data)); B.extend(data); views.append(v); return len(views) - 1
        def keep(i):
            if i not in copied: v = J['bufferViews'][i]; o = v.get('byteOffset', 0); copied[i] = view(s.b[o:o + v['byteLength']], v)
            return copied[i]
        acc = []
        for i in used:
            a = dict(J['accessors'][i])
            if i in s.new: a['bufferView'] = view(s.new[i].tobytes())
            elif 'bufferView' in a: a['bufferView'] = keep(a['bufferView'])
            if 'sparse' in a: a['sparse'] = {k: dict(v, bufferView=keep(v['bufferView'])) if isinstance(v, dict) else v for k, v in a['sparse'].items()}
            acc.append(a)
        for m in J.get('meshes', []):
            for p in m['primitives']:
                p['attributes'] = {k: A[v] for k, v in p['attributes'].items()}
                if 'indices' in p: p['indices'] = A[p['indices']]
                if 'targets' in p: p['targets'] = [{k: A[v] for k, v in q.items()} for q in p['targets']]
        for q in J.get('skins', []):
            if 'inverseBindMatrices' in q: q['inverseBindMatrices'] = A[q['inverseBindMatrices']]
        for a in J.get('animations', []):
            for q in a['samplers']: q['input'], q['output'] = A[q['input']], A[q['output']]
        for q in J.get('images', []):
            if 'bufferView' in q: q['bufferView'] = keep(q['bufferView'])
        while len(B) % 4: B.append(0)
        J['accessors'], J['bufferViews'], J['buffers'] = acc, views, [dict(byteLength=len(B))]; t = json.dumps(J, ensure_ascii=False, separators=(',', ':')).encode(); t += b' ' * (-len(t) % 4)
        with open(path + '.part', 'wb') as f: f.write(struct.pack('<4sIIII', b'glTF', 2, 28 + len(t) + len(B), len(t), 0x4E4F534A) + t + struct.pack('<II', len(B), 0x004E4942) + bytes(B))
        os.replace(path + '.part', path)

class Skin:
    """all skinned meshes of a file as one: V points, T triangles, label = which part and material a triangle belongs to"""
    def __init__(s, g):
        s.g = g; V, I, W, T, L, n = [], [], [], [], [], 0; s.labels = []; mats = g.j.get('materials', [])
        for q, name, p in g.primitives():
            a = p['attributes']
            if 'skin' not in q or 'JOINTS_0' not in a: continue
            sk = g.j['skins'][q['skin']]; x = g.get(a['POSITION']).astype(float); t = g.get(p['indices'], raw=True).astype(np.int64).reshape(-1, 3); V.append(x); I.append(np.array(sk['joints'])[g.get(a['JOINTS_0'], raw=True).astype(int)]); w = g.get(a['WEIGHTS_0']).astype(float); W.append(w / np.maximum(w.sum(1, keepdims=True), 1e-9)); T.append(t + n); n += len(x); s.labels.append(name + '/' + (mats[p['material']].get('name', '?') if 'material' in p else '-')); L.append(np.full(len(t), len(s.labels) - 1))
        if not V: raise ValueError(f'no skinned mesh in {g.path}')
        s.V, s.I, s.W, s.T, s.label = np.vstack(V), np.vstack(I), np.vstack(W), np.vstack(T).astype(np.int32), np.concatenate(L); s.ib = {}
        for sk in g.j['skins']:
            for j, m in zip(sk['joints'], g.get(sk['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)): s.ib[j] = m
        s.names = {g.names[j]: j for j in s.ib}
    def pose(s, world):
        """world: {bone name: 4x4}, so that a file without motion can use another file's"""
        K = np.zeros((len(s.g.nodes), 4, 4))
        for n, j in s.names.items():
            if n in world: K[j] = world[n] @ s.ib[j]
        A = (K[s.I] * s.W[..., None, None]).sum(1); return np.einsum('vij,vj->vi', A[:, :3, :3], s.V) + A[:, :3, 3]
