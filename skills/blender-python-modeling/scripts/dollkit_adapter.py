"""DollKit parts on an existing Blender rig, and read-only modular export checks.

For trusted local inputs. No setup, scene reset, inference, fixes or approvals.
"""
from contextlib import contextmanager
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

KIT = Path(__file__).resolve().parent / "dollkit"


def measured_loft(views, rows, material, *, segments=32, caps=False):
    """Build a DollKit mesh from aligned front and side silhouettes.

    Each row is (image_y, front_left, front_right, side_left, side_right),
    in pixels, ordered from hem to collar. No scene changes or rig reset.
    """
    import numpy as np
    from dollkit import geom

    data = np.asarray(rows, dtype=float)
    if (data.ndim != 2 or data.shape[1] != 5 or len(data) < 2
            or not np.isfinite(data).all() or np.any(np.diff(data[:, 0]) >= 0)
            or np.any(data[:, 1] >= data[:, 2]) or np.any(data[:, 3] >= data[:, 4])):
        raise ValueError("Expected finite, positive-width sections in decreasing image y")
    if type(segments) is not int or segments < 4:
        raise ValueError("Expected at least four samples per ring")

    # Traverse each ring in the same direction for either side-view orientation.
    angle = np.arange(segments) * (2 * math.pi / segments)
    rings = []
    for y, left, right, a, b in data:
        x = (left + right) / 2 - views.cx + (right - left) / 2 * np.cos(angle)
        side = (a + b) / 2 + views.sf * (b - a) / 2 * np.sin(angle)
        rings.append([views.fs(dx, px, y) for dx, px in zip(x, side)])
    if not np.isfinite(rings).all():
        raise ValueError("Invalid projection, check the view calibration")
    cap = "flat" if caps else None
    return geom.loft(rings, material, cap, cap)


def attach_part(rig, name, mesh, materials, weights, bone_names, *, scale, origin=(0, 0, 0)):
    """Add a rest-space DollKit Mesh. Columns name *target* deform bones explicitly.

    scale is Blender units per drawing pixel. origin is in the rig's local space.
    Do not transfer Body vertex indices, coefficients or bind transforms.
    """
    import bpy
    import numpy as np

    if rig.type != 'ARMATURE' or not name or bpy.data.objects.get(name):
        raise ValueError("Expected an existing armature and a fresh part name")
    if not math.isfinite(scale) or scale <= 0 or len(origin) != 3:
        raise ValueError("Expected positive scale and a local XYZ origin")
    names = list(bone_names)
    if (not names or len(set(names)) != len(names)
            or any(not rig.data.bones.get(n) or not rig.data.bones[n].use_deform for n in names)):
        raise ValueError("Map every weight column to a distinct deform bone")
    points = mesh.V[:, [0, 2, 1]] * (scale, -scale, scale) + origin
    w = np.asarray(weights, dtype=float)
    if (not len(points) or not np.isfinite(points).all()
            or w.shape != (len(points), len(names)) or not np.isfinite(w).all()
            or (w < 0).any() or not np.allclose(w.sum(axis=1), 1, atol=1e-6)
            or (np.count_nonzero(w, axis=1) > 4).any()):
        raise ValueError("Invalid rest positions or weights")
    mask = mesh.F >= 0
    if (not len(mesh.F) or (mask.sum(axis=1) < 3).any() or mesh.F.max() >= len(points)
            or not np.isfinite(mesh.UV[mask]).all()):
        raise ValueError("Invalid faces or UV coordinates")
    ids = sorted(set(map(int, mesh.M)))
    slots = [materials[k] for k in ids]
    data = bpy.data.meshes.new(name)
    obj = None
    try:
        data.from_pydata(points.tolist(), [], [r[r >= 0].tolist() for r in mesh.F])
        data.update()
        if data.validate() or len(data.loops) != mask.sum():
            raise ValueError("Topology changed during import")
        for mat in slots:
            data.materials.append(mat)
        uv = data.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", mesh.UV[mask].astype('float32').ravel())
        data.polygons.foreach_set("material_index", np.searchsorted(ids, mesh.M).astype('int32'))
        data.polygons.foreach_set("use_smooth", mesh.S)
        obj = bpy.data.objects.new(name, data)
        obj.parent = rig
        for col, bone in enumerate(names):
            group = obj.vertex_groups.new(name=bone)
            for i in np.flatnonzero(w[:, col]):
                group.add([int(i)], float(w[i, col]), 'REPLACE')
        obj.modifiers.new("Follow rig", 'ARMATURE').object = rig
        bpy.context.collection.objects.link(obj)
        return obj
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(data)
        raise


def labels(values, label, *, empty=False):
    if (not isinstance(values, list) or (not values and not empty)
            or not all(isinstance(v, str) and v.strip() for v in values)
            or len(values) != len(set(values))):
        raise ValueError("Missing or duplicate " + label)
    return values


def wardrobe(manifest, overrides=None):
    """Resolve the default outfit with optional slot -> item id (None to remove)."""
    items = manifest["items"]
    labels([it["id"] for it in items], "item id")
    labels([it["file"] for it in items], "part file")
    labels([it["slot"] for it in items if it["wornByDefault"]], "default slot")
    owners = labels([o for it in items for o in labels(it["objects"], "object")], "object owner")
    choices = {it['slot']: it['id'] for it in items if it['wornByDefault']}
    slots = {it['slot'] for it in items}
    for slot, item_id in (overrides or {}).items():
        if slot not in slots or (item_id is not None and not any(
                it['slot'] == slot and it['id'] == item_id for it in items)):
            raise ValueError("Unknown slot or mismatched item")
        choices[slot] = item_id
    active, hidden = set(), set()
    for it in items:
        labels([it["slot"]], "slot")
        if type(it["wornByDefault"]) is not bool:
            raise ValueError("Expected boolean wornByDefault")
        hide = set(labels(it["hidesWhenWorn"], "hide target", empty=True))
        if hide.difference(owners) or hide.intersection(it["objects"]):
            raise ValueError("Unknown or self-hidden object")
        if choices.get(it["slot"]) == it["id"]:
            active.update(it["objects"])
            hidden.update(hide)
    if not active - hidden:
        raise ValueError("No visible geometry")
    return active - hidden


@contextmanager
def preview_outfit(manifest, objects, overrides):
    """Temporarily switch object visibility in a working copy. No export or save."""
    import bpy
    visible = wardrobe(manifest, overrides)
    names = {n for it in manifest["items"] for n in it["objects"]}
    parts = [objects[n] for n in sorted(names)]
    if any(o.type != 'MESH' or o.name != n for n, o in zip(sorted(names), parts)):
        raise ValueError("Expected matching part objects")
    state = [(o, o.hide_viewport, o.hide_render) for o in parts]
    try:
        for obj in parts:
            obj.hide_viewport = obj.hide_render = obj.name not in visible
        bpy.context.view_layer.update()
        for obj in parts:
            if obj.name in visible and not obj.visible_get():
                raise ValueError("Part still hidden by view layer or collection: " + obj.name)
        yield visible
    finally:
        for obj, viewport, render in state:
            obj.hide_viewport, obj.hide_render = viewport, render
        bpy.context.view_layer.update()


def audit(directory, clips=()):
    """Read back actual joints, bind matrices, weights, clips, textures and item selection."""
    import numpy as np
    if str(KIT) not in sys.path:
        sys.path.insert(0, str(KIT))
    from dollkit.glb import Glb

    root = Path(directory).resolve(strict=True)
    refs = {}
    def resource(rel):
        path = (root / rel).resolve(strict=True)
        if Path(rel).is_absolute() or not path.is_relative_to(root) or not path.is_file() or not path.stat().st_size:
            raise ValueError("Expected a nonempty package file: " + rel)
        refs[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
        return path

    m = json.loads(resource('manifest.json').read_text(encoding='utf-8-sig'))
    visible = wardrobe(m)
    skel = m['skeleton']
    names = labels([b['name'] for b in skel['bones']], 'bone')
    if skel['count'] != len(names):
        raise ValueError('Skeleton count mismatch')
    parents = {b['name']: b['parent'] for b in skel['bones']}
    labels([m['files'][k] for k in ('editable', 'fbx', 'dressed')] +
           [it['file'] for it in m['items']], 'package path')
    for k in ('editable', 'fbx'):
        resource(m['files'][k])
    files = [(m['files']['dressed'], visible)]
    for item in m['items']:
        files.append((item['file'], set(item['objects'])))
        for mat in item['materials']:
            for tex in mat['textures'].values():
                resource(tex)
    bind = order = None
    for file, expected in files:
        glb = Glb(str(resource(file)))
        skin, = glb.j['skins']
        joints = skin['joints']
        actual = [glb.names[i] for i in joints]
        if len(actual) != len(names) or set(actual) != set(names) or (order and actual != order):
            raise ValueError(file + ': inconsistent joint set or order')
        order = actual
        for i in joints:
            parent = glb.parent.get(i)
            if (glb.names[parent] if parent in joints else None) != parents[glb.names[i]]:
                raise ValueError(file + ': different bone hierarchy')
        matrices = glb.get(skin['inverseBindMatrices'])
        if (matrices.shape != (len(order), 16) or not np.isfinite(matrices).all()
                or (bind is not None and not np.allclose(bind, matrices, atol=1e-6))):
            raise ValueError(file + ': incompatible inverse bind matrices')
        bind = matrices
        nodes = [q for q in glb.nodes if 'mesh' in q]
        if set(labels([q['name'] for q in nodes], 'mesh')) != expected:
            raise ValueError(file + ': wrong visible parts')
        for image in glb.j.get('images', []):
            if 'bufferView' not in image:
                resource(str(Path(file).parent / image['uri']))
        for q in nodes:
            if q.get('skin') != 0 or not glb.j['meshes'][q['mesh']]['primitives']:
                raise ValueError(file + ': missing skin or primitives')
            for primitive in glb.j['meshes'][q['mesh']]['primitives']:
                at = primitive['attributes']
                pos, norm, w, j = (glb.get(at[k]) for k in ('POSITION','NORMAL','WEIGHTS_0','JOINTS_0'))
                if (not len(pos) or pos.shape != (len(pos), 3) or norm.shape != pos.shape
                        or w.shape != (len(pos), 4) or w.shape != j.shape
                        or any(not np.isfinite(v).all() for v in (pos, norm, w, j))
                        or (np.linalg.norm(norm,axis=1) < .5).any() or (w < 0).any()
                        or (abs(w.sum(axis=1) - 1) > .02).any() or 'WEIGHTS_1' in at
                        or (j < 0).any() or (j >= len(order)).any()):
                    raise ValueError(file + ': invalid mesh attributes or weights')
        if file == files[0][0]:
            found = labels([a['name'] for a in glb.anims], 'clip', empty=True)
            if set(clips) - set(found):
                raise ValueError('Missing clips: ' + str(sorted(set(clips) - set(found))))
    return dict(scope='dollkit-package', visible=sorted(visible), joints=order, clips=found,
                files=refs, visual_review='pending', motion_review='pending')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--clip', action='append', default=[])
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.directory, args.clip)
    with args.report.open('x', encoding='utf8') as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
