"""Rest-space paper wardrobe tools for an editable native GNM V4 rig."""
from math import cos, sin, tau
import numpy as np
import bpy
from mathutils import Vector
from garment_fit import BodyFit


def surface_grid(rows, loop):
    size = len(rows[0])
    if size < 2 or any(len(row) != size for row in rows):
        raise ValueError("Cross sections must have matching point counts")
    faces = []
    for start in range(0, (len(rows)-1)*size, size):
        for j in range(size if loop else size-1):
            a, b = start+j, start+(j+1) % size
            faces.append((a, b, b+size, a+size))
    return [p for row in rows for p in row], faces


def blend(a, b, t):
    t = min(1., max(0., t))
    return {a: 1-t, b: t}


def oval(z, rx, ry, cy=0, count=32, pleat=0):
    return [(sin(t)*(rx+off), cy-cos(t)*(ry+off), z)
            for j in range(count) for t, off in [(j*tau/count, pleat*(j % 2))]]


def paper(name, rgb, metal=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1.)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bs = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = mat.diffuse_color
    bs.inputs["Metallic"].default_value = metal
    bs.inputs["Roughness"].default_value = .39 if metal else .8
    if name in {"ivory", "silk", "jade", "hair", "lock", "gold", "blue", "skin", "pearl"}:
        # Low-contrast grain plus a shallow relief, at human scale.
        link = mat.node_tree.links.new
        tex = nodes.new("ShaderNodeTexCoord")
        tex.location = (-1060, 0)
        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-830, 0)
        link(tex.outputs["Object"], noise.inputs["Vector"])
        noise.inputs["Scale"].default_value = 600
        noise.inputs["Detail"].default_value = 3
        bump = nodes.new("ShaderNodeBump")
        bump.location = (-470, -240)
        bump.inputs["Strength"].default_value = .19 if name == "skin" else .32
        bump.inputs["Distance"].default_value = .00048
        link(noise.outputs["Fac"], bump.inputs["Height"])
        link(bump.outputs["Normal"], bs.inputs["Normal"])
        tint = nodes.new("ShaderNodeMixRGB")
        tint.location = (-460, 80)
        tint.inputs[1].default_value = (*[c*.73 for c in rgb], 1.)
        tint.inputs[2].default_value = (*[c*1.19 for c in rgb], 1.)
        link(noise.outputs["Fac"], tint.inputs[0])
        link(tint.outputs[0], bs.inputs["Base Color"])
    if name == "blue":
        bs.inputs["Alpha"].default_value = .60
        bs.inputs["Sheen Weight"].default_value = .4
    return mat


class Wardrobe:
    def __init__(self, body, rig, materials, name="Wardrobe"):
        if bpy.data.collections.get(name):
            raise ValueError("Start from a fresh snapshot or give this outfit a unique name")
        self.fit = BodyFit.from_objects(body, rig)
        self.body, self.rig, self.materials = body, rig, materials
        self.root = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(self.root)
        self.parts = {}
        self.s = self.fit.scale
        self.anchors = self.fit.anchor

    def mesh(self, part, name, points, faces, material, bind, thickness=0):
        if part not in self.parts:
            self.parts[part] = bpy.data.collections.new(self.root.name + " · " + part)
            self.root.children.link(self.parts[part])
        data = bpy.data.meshes.new(name)
        data.from_pydata(points, [], faces)
        data.update()
        if data.validate() or not data.polygons:
            raise ValueError(f"Invalid surface: {name}")
        data.materials.append(self.materials[material])
        obj = bpy.data.objects.new(name, data)
        self.parts[part].objects.link(obj)
        obj["wardrobe_part"] = part
        obj.parent = self.rig
        if isinstance(bind, str):
            bind = [{bind: 1.}] * len(points)
        if len(bind) != len(points):
            raise ValueError("Provide a binding for every vertex")
        buckets = {}
        for i, row in enumerate(bind):
            if abs(sum(row.values())-1) > 1e-5:
                raise ValueError("Unnormalized weights")
            for bone, w in row.items():
                if not 0 <= w <= 1 or not self.rig.data.bones[bone].use_deform:
                    raise ValueError(f"Invalid bone or weight: {bone}")
                if w > 0:
                    buckets.setdefault((bone, float(w)), []).append(i)
        for (bone, w), ids in buckets.items():
            group = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
            group.add(ids, w, "REPLACE")
        obj.modifiers.new("Follow rig", "ARMATURE").object = self.rig
        if thickness:
            mod = obj.modifiers.new("Cut edge", "SOLIDIFY")
            mod.thickness = thickness*self.s
            mod.offset = 0
        return obj

    def loft(self, part, name, rows, material, bind, loop=True, thick=.001):
        points, faces = surface_grid(rows, loop)
        if callable(bind):
            bind = [bind(i, p) for i, row in enumerate(rows) for p in row]
        return self.mesh(part, name, points, faces, material, bind, thick)

    def sweep(self, part, name, path, widths, material, bind, depth=.24, axis=(0, -1, 0), sides=6):
        """Width is half-span. Transport a transverse frame along the centreline."""
        path = [Vector(p) for p in path]
        if len(path) != len(widths):
            raise ValueError("One radius per guide point")
        rows = []
        for i, (center, width) in enumerate(zip(path, widths)):
            if width <= 0:
                raise ValueError("Use a small positive tip radius")
            tangent = (path[min(i+1, len(path)-1)] - path[max(0, i-1)]).normalized()
            if not tangent.length:
                raise ValueError("Collapsed guide segment")
            if i == 0:
                u = tangent.cross(Vector(axis))
                if u.length < .001:
                    u = tangent.orthogonal()
            else:
                u = last.rotation_difference(tangent) @ u
            u.normalize()
            v = tangent.cross(u)
            rows.append([center + float(width) * (cos(t)*u + float(depth)*sin(t)*v)
                         for t in (tau*j/sides for j in range(sides))])
            last = tangent
        points, faces = surface_grid(rows, True)
        faces.extend([tuple(reversed(range(sides))), tuple(range(len(points)-sides, len(points)))])
        return self.mesh(part, name, points, faces, material, bind)

    def controls(self, specs):
        """Add independent FK bones without changing native rest joints."""
        if bpy.context.mode != "OBJECT":
            raise ValueError("Start in Object Mode")
        rig = self.rig
        if any(n in rig.data.bones for n in specs):
            raise ValueError("Accessory bone name already in use")
        bpy.context.view_layer.objects.active = rig
        rig.select_set(True)
        group = rig.data.collections.new(self.root.name)
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            for name, (parent, start, end) in specs.items():
                bone = rig.data.edit_bones.new(name)
                bone.head, bone.tail = start, end
                bone.parent = rig.data.edit_bones[parent]
                group.assign(bone)
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")

    def skin_weights(self, allowed):
        """Blend four nearest rest skin samples, restricting influences to the requested region."""
        from mathutils.kdtree import KDTree

        groups = {self.body.vertex_groups[n].index: n for n in allowed
                  if self.rig.data.bones[n].use_deform}
        skin = self.fit.indices("skin_exterior")
        tree = KDTree(len(skin))
        samples = {}
        for index in skin.tolist():
            v = self.body.data.vertices[index]
            weights = {groups[g.group]: g.weight for g in v.groups if g.group in groups}
            if sum(weights.values()) > .5:
                tree.insert(v.co, index)
                samples[index] = weights
        if len(samples) < 4:
            raise ValueError("Insufficient weighted skin for garment")
        tree.balance()

        def interpolate(row, position):
            values = {}
            for _, index, distance in tree.find_n(position, 4):
                for name, weight in samples[index].items():
                    values[name] = values.get(name, 0.) + weight / max(distance, 1e-7)
            total = sum(values.values())
            return {name: w/total for name, w in values.items()}

        return interpolate

    def profile(self, level, ease=0):
        p = self.fit.section(level)
        lo, hi = p.min(0), p.max(0)
        center = (hi+lo)/2
        radii = (hi-lo)[:2]/2
        # Expand to contain the entire section, including non-elliptical corners.
        radii *= np.linalg.norm((p[:, :2]-center[:2])/radii, axis=1).max()
        return (center[2], *(radii+ease*self.s), center[1])
