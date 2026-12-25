"""Index-only collapse for aligned morphs. Requires a trusted meshoptimizer v0.25 library."""

import ctypes as ct
from pathlib import Path
import numpy as np


def features(vertices, deltas, pigment, components=10):
    # PCA is only a metric for collapse costs. Never reconstruct animation from it.
    fields = deltas.reshape(len(vertices), -1).astype(float)
    _, vectors = np.linalg.eigh(fields.T @ fields)
    extent = np.ptp(vertices, axis=0).max()
    if extent <= 0:
        raise ValueError("Empty bounds")
    return np.column_stack(
        [pigment * 0.036, fields @ vectors[:, -components:] / extent * 1.6]
    )


def reduce_faces(library, vertices, quads, deltas, pigment, lock, target):
    """Return source IDs and compact triangles. Inputs share vertex order, deltas [V,K,3]."""
    xyz = np.ascontiguousarray(vertices, dtype="f")
    n = len(xyz)
    if (
        xyz.shape != (n, 3)
        or deltas.ndim != 3
        or not deltas.shape[1]
        or deltas.shape[::2] != (n, 3)
        or pigment.shape != (n, 3)
        or np.shape(lock) != (n,)
        or target < 1
    ):
        raise ValueError("Mismatched mesh, morph or mask dimensions")
    if (
        quads.ndim != 2
        or quads.shape[1] != 4
        or not quads.size
        or quads.dtype.kind not in "iu"
        or quads.min() < 0
        or quads.max() >= n
    ):
        raise ValueError("Invalid quad indices")
    if not all(np.isfinite(a).all() for a in (xyz, deltas, pigment)):
        raise ValueError("Nonfinite attribute")
    tri = np.ascontiguousarray(quads[:, [0, 1, 2, 0, 2, 3]], dtype=np.uint32)
    attrs = np.ascontiguousarray(features(xyz, deltas, pigment), dtype="f")
    weights = np.ones(attrs.shape[1], dtype="f")
    mask = np.ascontiguousarray(np.asarray(lock, bool), dtype=np.uint8)
    out = np.empty(tri.size, dtype=np.uint32)
    fn = ct.CDLL(str(Path(library).resolve())).meshopt_simplifyWithAttributes
    ptr, size = ct.c_void_p, ct.c_size_t
    fn.restype = size
    fn.argtypes = [
        ptr,
        ptr,
        size,
        ptr,
        size,
        size,
        ptr,
        size,
        ptr,
        size,
        ptr,
        size,
        ct.c_float,
        ct.c_uint,
        ptr,
    ]
    count = fn(
        out.ctypes.data,
        tri.ctypes.data,
        tri.size,
        xyz.ctypes.data,
        n,
        12,
        attrs.ctypes.data,
        attrs.strides[0],
        weights.ctypes.data,
        len(weights),
        mask.ctypes.data,
        min(int(target) * 3, tri.size),
        1.0,
        0,
        None,
    )
    if not count or count > tri.size or count % 3:
        raise ValueError("Invalid simplifier output")
    keep, ids = np.unique(out[:count], return_inverse=True)
    if keep[-1] >= n or np.setdiff1d(np.flatnonzero(mask), keep).size:
        raise ValueError("Lost protected vertices")
    return keep, ids.reshape(-1, 3)


def corner_uv(vertices, quads, uv, triangles):
    """Choose among incident UV corners by nearest original face centre at seams."""
    if uv.shape != (*quads.shape, 2):
        raise ValueError("Missing corner UVs")
    neighbors = [[] for _ in vertices]
    centers = vertices[quads].mean(axis=1)
    for f, row in enumerate(quads):
        for c, v in enumerate(row):
            neighbors[v].append((f, c))
    result = np.empty((*triangles.shape, 2), dtype="f")
    for row, point, dst in zip(triangles, vertices[triangles].mean(axis=1), result):
        for i, v in enumerate(row):
            f, c = min(
                neighbors[v], key=lambda pair: np.sum((centers[pair[0]] - point) ** 2)
            )
            dst[i] = uv[f, c]
    return result
