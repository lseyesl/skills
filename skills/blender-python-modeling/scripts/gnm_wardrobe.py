"""Rest-space wardrobe on a retopologized GNM NPC (Blender 4.3, Object mode)."""
import bpy
import bmesh
from gnm_npc import bake


def subset(source, faces, name, *, rigid=False):
    """Independent bound copy. Preserve custom normals, weights, UVs and keys."""
    keep = set(faces)
    mesh = source.data
    if not keep or not keep <= set(range(len(mesh.polygons))):
        raise ValueError("Empty or invalid face set: " + name)
    obj = source.copy()
    obj.data = mesh.copy()
    obj.name = name
    bpy.context.collection.objects.link(obj)
    if rigid and obj.data.shape_keys:
        obj.shape_key_clear()
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        layer = bm.loops.layers.int.new("gnm_source_loop")
        for face in bm.faces:
            for loop, index in zip(face.loops, mesh.polygons[face.index].loop_indices):
                loop[layer] = index
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep],
                         context="FACES")
        indices = [l[layer] for f in bm.faces for l in f.loops]
        bm.loops.layers.int.remove(layer)
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()
    if mesh.has_custom_normals:
        normals = mesh.corner_normals
        obj.data.normals_split_custom_set([normals[i].vector[:] for i in indices])
    return obj


def split_parts(source, classify):
    """Partition a generated kit by polygon. Never discard the input implicitly."""
    parts = {}
    for poly in source.data.polygons:
        parts.setdefault(classify(poly), []).append(poly.index)
    return {name: subset(source, faces, name) for name, faces in parts.items()}


def fit_panel(body, faces, name, ease=0.0):
    """Cut a fitted panel and pin its boundary to the existing skinned seam."""
    selected = set(faces)
    seam = set()
    for p in body.data.polygons:
        if p.index not in selected:
            seam.update(p.vertices)
    used = {i for f in selected for i in body.data.polygons[f].vertices}
    keys = body.data.shape_keys
    if keys and any((k.data[i].co - keys.reference_key.data[i].co).length > 1e-6
                    for k in list(keys.key_blocks)[1:] for i in used):
        raise ValueError("Mask overlaps animated shape keys")
    panel = subset(body, selected, name, rigid=True)
    # BMesh retains source vertex order on deletion.
    for v, i in zip(panel.data.vertices, sorted(used), strict=True):
        origin = body.data.vertices[i]
        if (v.co - origin.co).length > 1e-6:
            raise ValueError("Unexpected remap")
        if i not in seam:
            v.co += origin.normal * ease
    panel.data.update()
    return panel


def fit_outfit(body, identity, covered, **frame):
    """Apply the same identity field to rig, keys and all modules, then mask."""
    rig = body.find_armature()
    keep = set(range(len(body.data.polygons))) - set(covered)
    if not rig or not keep or len(keep) == len(body.data.polygons):
        raise ValueError("Require a bound body and partial coverage")
    bake(rig, identity, **frame)
    name = body.name
    body.name = "GNM.Full." + name
    visible = subset(body, keep, name)
    body.hide_set(True)
    body.hide_render = True
    visible["gnm_hidden_faces"] = len(body.data.polygons) - len(visible.data.polygons)
    return visible


def merge_copy(parts, name, *, flat_colors=False):
    """Join static-topology modules on disposable copies, never join a keyed face."""
    parts = list(parts)
    rig = parts[0].find_armature()
    if not rig or any(o.find_armature() != rig or o.data.shape_keys for o in parts):
        raise ValueError("Expected unkeyed pieces bound to one rig")
    bpy.ops.object.select_all(action="DESELECT")
    copies = []
    for part in parts:
        obj = part.copy()
        obj.data = part.data.copy()
        bpy.context.collection.objects.link(obj)
        obj.select_set(True)
        copies.append(obj)
    bpy.context.view_layer.objects.active = copies[0]
    if len(copies) > 1:
        bpy.ops.object.join()
    obj = copies[0]
    obj.name = name
    if flat_colors:
        mesh = obj.data
        layer = mesh.color_attributes.new(name="GNM Ink", type="FLOAT_COLOR", domain="CORNER")
        for p in mesh.polygons:
            m = mesh.materials[p.material_index]
            color = m.diffuse_color
            if m.use_nodes:
                base = m.node_tree.nodes["Principled BSDF"].inputs["Base Color"]
                if base.is_linked:
                    raise ValueError("Only constant pigments can be packed")
                color = base.default_value
            for i in p.loop_indices:
                layer.data[i].color = color
        mesh.materials.clear()
        mat = bpy.data.materials.new(name + " Ink")
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        attr = nodes.new("ShaderNodeVertexColor")
        attr.layer_name = layer.name
        mat.node_tree.links.new(attr.outputs[0], nodes["Principled BSDF"].inputs["Base Color"])
        mesh.materials.append(mat)
    return obj
