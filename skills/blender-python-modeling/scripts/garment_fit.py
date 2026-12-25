"""Metric rest-space measurements on a native GNM Body in Blender coordinates."""
import numpy as np


class BodyFit:
    """Use the undeformed Body mesh and matching rest joints, not a posed bounding box."""

    def __init__(self, vertices, quads, joints, regions):
        self.xyz = np.asarray(vertices, dtype=float)
        self.faces = np.asarray(quads, dtype=int)
        self.joints = {k: np.array(v, dtype=float) for k, v in joints.items()}
        self.regions = regions
        if self.xyz.shape != (37105, 3) or self.faces.shape != (37000, 4):
            raise ValueError("Requires native Body V4 topology before retopology")
        if not np.isfinite(self.xyz).all():
            raise ValueError("Invalid vertex data")
        self.bottom = self.xyz[:, 2].min()
        self.height = self.xyz[:, 2].max() - self.bottom
        self.scale = self.height / 1.71
        if not .5 < self.height < 3:
            raise ValueError("Expected Z-up human scale in metres")
        self.levels = dict(hips=self.anchor("hips")[2], chest=self.anchor("spine_3")[2],
                           waist=self.anchor("spine_2")[2] - .025*self.scale,
                           neck=self.anchor("neck")[2] + .049*self.scale)
        self._cache = {}
        # Avoid catching the upper shoulder where the neck meets the trapezius.
        levels = np.linspace(self.levels["neck"], self.anchor("head")[2] - .022*self.scale, 6)
        self.levels["neck"] = min(levels, key=lambda z: np.ptp(self.section(z)[:, 0]))

    @classmethod
    def from_objects(cls, body, rig):
        if body.find_armature() != rig or not (rig.matrix_world.inverted() @ body.matrix_world).is_identity:
            raise ValueError("Body must share the original rig coordinate space")
        groups = {g.index: g.name[7:] for g in body.vertex_groups if g.name.startswith("region.")}
        regions = {n: [] for n in groups.values()}
        for v in body.data.vertices:
            for g in v.groups:
                if g.group in groups and g.weight:
                    regions[groups[g.group]].append(v.index)
        return cls([tuple(v.co) for v in body.data.vertices],
                   [tuple(p.vertices) for p in body.data.polygons],
                   {b.name: tuple(b.head_local) for b in rig.data.bones}, regions)

    def anchor(self, name):
        if name == "head_top":
            return self.xyz[self.xyz[:, 2].argmax()].copy()
        if name in ("left_ear", "right_ear"):
            ears = self.surface("ears")
            return ears[ears[:, 0] * (1 if name.startswith("left") else -1) > 0].mean(0)
        return self.joints[name].copy()

    def indices(self, name):
        if name in self.regions:
            return np.array(self.regions[name], dtype=int)
        x, y, z = self.xyz.T
        if name in ("left_foot", "right_foot"):
            side = 1 if name.startswith("left") else -1
            mask = (side*x > 0) & (z < self.anchor(name)[2] + .025*self.scale)
        elif name == "scalp":
            center = self.anchor("head")
            eye = self.anchor("left_eye")
            mask = (z > eye[2] + np.where(y < center[1] - .024*self.scale,
                                           .035*self.scale, -.038*self.scale))
        else:
            raise KeyError(name)
        return np.flatnonzero(mask & np.isin(np.arange(len(x)), self.regions["skin_exterior"]))

    def surface(self, name):
        return self.xyz[self.indices(name)]

    def section(self, level):
        """Trace closed edge-crossing loops and select the axial torso, excluding arms."""
        z = float(self.levels.get(level, level))
        if z in self._cache:
            return self._cache[z]
        key_z = z
        z += self.scale * 1e-8
        heights = self.xyz[:, 2]
        ring = heights[self.faces]
        cut = self.faces[(ring.min(1) <= z) & (ring.max(1) > z)]
        links, points = {}, {}
        for face in cut.tolist():
            crossings = []
            for a, b in zip(face, face[1:] + face[:1]):
                if (heights[a] <= z) == (heights[b] <= z):
                    continue
                key = tuple(sorted((a, b)))
                t = (z - heights[a]) / (heights[b] - heights[a])
                points[key] = self.xyz[a] + t*(self.xyz[b] - self.xyz[a])
                crossings.append(key)
            for a, b in zip(crossings[::2], crossings[1::2]):
                links.setdefault(a, []).append(b)
                links.setdefault(b, []).append(a)
        loops = []
        while links:
            start = node = next(iter(links))
            order = []
            while node in links:
                order.append(points[node])
                adjacent = links.pop(node)
                node = next((k for k in adjacent if k in links), None)
            if len(order) > 3 and start in adjacent:
                arr = np.array(order)
                if arr[:, 0].min() < 0 < arr[:, 0].max():
                    loops.append(arr)
        if not loops:
            raise ValueError(f"No closed central section at {level}")
        result = max(loops, key=lambda a: np.ptp(a[:, 0]))
        self._cache[key_z] = result
        return result

    def report(self):
        stats = {}
        for name in self.levels:
            points = self.section(name)
            stats[name] = dict(min=points.min(0).tolist(), max=points.max(0).tolist(),
                               perimeter=float(np.linalg.norm(points - np.roll(points, 1, axis=0), axis=1).sum()))
        return dict(height=float(self.height), sections=stats,
                    anchors={n: self.anchor(n).tolist() for n in
                             ("head_top", "left_ear", "right_ear", "left_hand", "right_hand",
                              "left_foot", "right_foot", "left_toe_base", "right_toe_base")},
                    regions={n: len(self.indices(n)) for n in ("scalp", "left_foot", "right_foot")})
