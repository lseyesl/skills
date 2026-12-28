"""Blender integration for measured profiles and lined, slit garments."""
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/dollkit'))
from dollkit import geom
from dollkit.fitted_sections import Section, fitted_loft, interpolate_sections
from dollkit.garment_panels import garment_panels


def check_solid(name, part):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, -z, y) for x, y, z in part.V], [],
                     [[int(i) for i in face if i >= 0] for face in part.F])
    mesh.update()
    assert not mesh.validate(verbose=True), name
    bm = bmesh.new()
    bm.from_mesh(mesh)
    try:
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges), name
        assert all(f.calc_area() > 1e-7 for f in bm.faces), name
        assert bm.calc_volume(signed=True) > 0, name
    finally:
        bm.free()
        bpy.data.meshes.remove(mesh)
    assert np.isfinite(part.UV).all() and len(part.UV) == len(part.F)


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("expected invalid input to fail")


rows = [Section(0, 30, 21, 16, 4), Section(40, 26, 18, 14, 3),
        Section(60, 23, 15, 12, 2, cx=1, cz=-2)]
assert np.allclose(rows[0].points([0, 180]), [[0, 0, 21], [0, 0, -16]])
assert np.isclose(rows[0].points([45])[0, 0], 30 / 2**.25)
assert np.allclose(rows[-1].points([0])[0], [1, 60, 13])
fit = interpolate_sections(rows, (40, 1, 39, 41))
assert [s.y for s in fit] == [0, 1, 39, 40, 41, 60]
assert fit[3] == rows[1] and 26 < fit[2].rx < 30
body = fitted_loft(rows, 'Body', supports=(1, 39, 41), caps=True)
assert len(body.V) == 48 * 6 + 2
check_solid('Body', body)

parts = garment_panels(rows, 'Fabric', thickness=.5, lining='Inside', edge='Hem',
                       slit_y=20, overlap=5, trim='Gold', trim_radius=.3)
assert set(parts) == {'front', 'back', 'front_trim', 'back_trim'}
trees = {}
for name, part in parts.items():
    check_solid(name, part)
    tree = BVHTree.FromPolygons(part.V, part.tris(), all_triangles=True)
    assert not tree.overlap(tree), name
    trees[name] = tree
for a in ['front', 'front_trim']:
    for b in ['back', 'back_trim']:
        assert not trees[a].overlap(trees[b]), (a, b)
for name in ['front', 'back']:
    part = parts[name]
    assert set(part.M) == {geom.mat(m) for m in ('Fabric', 'Inside', 'Hem')}
    outer = part.V[np.unique(part.F[part.M == geom.mat('Fabric')])]
    inner = part.V[np.unique(part.F[part.M == geom.mat('Inside')])]
    distances = np.linalg.norm(outer[:, None] - inner[None], axis=2)
    assert np.allclose(distances.min(axis=1), .5)
    trim = parts[name + '_trim']
    # Every pipe vertex lies one radius from a real perimeter sample.
    assert len(trim.V) == 8 * (2 * 24 + 2 * 3)
    assert np.allclose(np.linalg.norm(trim.V[:, None] - outer[None], axis=2).min(axis=1), .3)
    depths = [outer[outer[:, 1] == y, 2] for y in [0, 20, 60]]
    if name == 'front':
        assert depths[0].min() > 0 and np.isclose(depths[1].min(), 0)
        assert depths[2].min() < -2
    else:
        assert depths[0].max() < 0 and np.isclose(depths[1].max(), 0)
        assert np.isclose(depths[2].max(), -2)
assert set(garment_panels(rows, 'Fabric', thickness=.5)) == {'front', 'back'}

reject(lambda: Section(0, 10, np.nan, 5))
reject(lambda: Section(0, 10, 8, -5))
reject(lambda: Section(0, 10, 8, 5, power=1))
reject(lambda: fitted_loft(rows[::-1], 'Body'))
reject(lambda: fitted_loft(rows, 'Body', nu=7))
reject(lambda: interpolate_sections(rows, (62,)))
for bad in [dict(slit_y=0), dict(slit_y=60), dict(overlap=-5), dict(slit_angle=180),
            dict(trim='Gold', trim_radius=0), dict(thickness=0), dict(thickness=20)]:
    reject(lambda: garment_panels(rows, 'Fabric', **{'thickness': .5, **bad}))
print('DOLLKIT_PANELS_OK', bpy.app.version_string)
