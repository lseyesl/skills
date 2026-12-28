"""Independent lined panels cut from a fitted DollKit profile."""
import numpy as np

from . import geom
from .fitted_sections import _finite, interpolate_sections


def _boundary(grid):
    """Walk the actual outer grid perimeter once, omitting duplicate corners."""
    return np.concatenate((grid[0, :-1], grid[:-1, -1],
                           grid[-1, :0:-1], grid[:0:-1, 0]))


def _piping(path, normals, radius, material):
    # Unlike a sampled spline, adjacent hem and slit segments can differ in
    # length by an order of magnitude. Bisect their unit tangents at corners.
    outgoing = geom.nz(np.roll(path, -1, axis=0) - path)
    tangent = geom.nz(outgoing + np.roll(outgoing, 1, axis=0))
    side = geom.nz(np.cross(tangent, normals))
    up = np.cross(side, tangent)
    angle = np.arange(8)[None, :, None] * np.pi / 4
    rings = path[:, None] + radius * (np.cos(angle) * up[:, None]
                                     + np.sin(angle) * side[:, None])
    return geom.weld(geom.grid(np.concatenate((rings, rings[:1])),
                               material, closed_u=True))


def garment_panels(rows, material, *, thickness, lining=None, edge=None,
                   supports=(), slit_y=None, slit_angle=12., overlap=0.,
                   trim=None, trim_radius=.3, nu=24):
    """Return front/back meshes and optional front_trim/back_trim tubes.

    nu intervals per panel. At each side the hem opens by slit_angle degrees,
    closing at slit_y. Above it the front wraps over the back by overlap
    degrees. Angles use Section.points coordinates, lengths are in pixels.
    """
    _finite(thickness, slit_angle, overlap, trim_radius)
    if not isinstance(nu, int) or nu < 4 or nu % 2:
        raise ValueError("nu must be even and at least four")
    if not 0 <= overlap < 90 or not 0 < slit_angle < 180:
        raise ValueError("overlap or slit angle out of range")
    if thickness <= 0 or (trim is not None and trim_radius <= 0):
        raise ValueError("thickness and trim radius must be positive")
    rows = tuple(rows)
    supports = tuple(supports)
    if slit_y is not None:
        _finite(slit_y)
        supports += (slit_y,)
    sections = interpolate_sections(rows, supports)
    bottom, top = sections[0].y, sections[-1].y
    if slit_y is not None and not bottom < slit_y < top:
        raise ValueError("slit apex must lie strictly between hem and top")
    radius = min(min(s.rx, s.front, s.back) for s in sections)
    if thickness >= radius or (trim is not None and trim_radius >= radius):
        raise ValueError("thickness or piping too large for profile")

    result = {}
    u = np.linspace(-1., 1., nu + 1)
    for name, center in [('front', 0.), ('back', 180.)]:
        rings = []
        for s in sections:
            gap = lap = 0.
            if slit_y is None:
                lap = overlap
            elif s.y < slit_y:
                gap = slit_angle * (slit_y - s.y) / (slit_y - bottom)
            else:
                lap = overlap * (s.y - slit_y) / (top - slit_y)
            arc = 90. - gap / 2 + (lap if name == 'front' else 0.)
            points = s.points(center + u * arc)
            if name == 'front' and overlap:
                # Lift just the side seam allowances clear of the back layer.
                rise = thickness + (2 * trim_radius if trim is not None else 0.)
                weight = np.clip((abs(u) * arc - 65.) / 25., 0., 1.)
                points[:, 0] += np.sign(u) * weight * rise
            rings.append(points)
        outer = np.array(rings)
        sheet, _, normals = geom.sheet(outer, material, th=thickness,
                                       lining=lining, edge=edge)
        if len(sheet.V) != 2 * len(sections) * (nu + 1):
            raise ValueError("panel collapsed at DollKit weld precision")
        result[name] = sheet
        if trim is not None:
            path = _boundary(outer)
            piping = _piping(path, _boundary(normals), trim_radius, trim)
            if len(piping.V) != len(path) * 8:
                raise ValueError("trim collapsed at DollKit weld precision")
            result[name + '_trim'] = piping
    return result
