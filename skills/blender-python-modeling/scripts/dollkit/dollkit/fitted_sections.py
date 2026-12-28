"""Measured superellipses in DollKit pixels (+Y up, +Z front)."""
from dataclasses import dataclass, astuple
from numbers import Real

import numpy as np

from . import geom


def _finite(*values):
    if any(isinstance(v, bool) or not isinstance(v, Real) or not np.isfinite(v)
           for v in values):
        raise ValueError("expected finite numeric dimensions")


@dataclass(frozen=True)
class Section:
    """Half-width and independent front/back depths measured from (cx, cz)."""
    y: float
    rx: float
    front: float
    back: float
    power: float = 3.
    cx: float = 0.
    cz: float = 0.

    def __post_init__(self):
        _finite(*astuple(self))
        if min(self.rx, self.front, self.back) <= 0 or not 1 < self.power <= 16:
            raise ValueError("positive radii and 1 < power <= 16 required")

    def points(self, degrees):
        """Sample normalized angles from front toward +X. Power 2 gives half-ellipses."""
        angles = np.radians(np.atleast_1d(degrees).astype(float))
        if angles.ndim != 1 or not np.isfinite(angles).all():
            raise ValueError("expected finite angles")
        x, z = np.sin(angles), np.cos(angles)
        # Project rays onto the unit Lp ball to avoid sparse points near flat sides.
        r = (abs(x)**self.power + abs(z)**self.power)**(-1 / self.power)
        return np.column_stack((self.cx + self.rx * x * r,
                                np.full_like(x, self.y),
                                self.cz + np.where(z >= 0, self.front, self.back) * z * r))


def interpolate_sections(rows, supports=()):
    """Keep all measured rows, inserting PCHIP support loops at absolute heights."""
    rows = tuple(rows)
    if len(rows) < 2 or not all(isinstance(row, Section) for row in rows):
        raise ValueError("supply at least two Section objects")
    values = np.array([astuple(row) for row in rows], float)
    y = values[:, 0]
    if np.any(np.diff(y) <= 0):
        raise ValueError("sections must ascend strictly from hem to top")
    supports = tuple(supports)
    _finite(*supports)
    if any(not y[0] <= h <= y[-1] for h in supports):
        raise ValueError("support outside measured range")
    known = {row.y: row for row in rows}
    extra = sorted(set(supports).difference(known))
    if extra:
        for h, dims in zip(extra, geom.pch(y, values[:, 1:], extra)):
            known[h] = Section(h, *dims)
    return [known[h] for h in sorted(known)]


def fitted_loft(rows, material, *, supports=(), nu=48, caps=False):
    """Build an open surface or cap both ends, retaining four axial landmarks."""
    if not isinstance(nu, int) or nu < 8 or nu % 4:
        raise ValueError("nu must be a multiple of four and at least eight")
    angles = np.arange(nu) * (360 / nu)
    rings = [row.points(angles) for row in interpolate_sections(rows, supports)]
    cap = 'flat' if caps else None
    mesh = geom.loft(rings, material, cap, cap)
    if len(mesh.V) != len(rings) * nu + (2 if caps else 0):
        raise ValueError("loops collapsed at DollKit weld precision")
    return mesh
