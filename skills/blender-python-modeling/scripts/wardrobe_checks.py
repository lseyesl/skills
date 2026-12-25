"""Read-only screening of evaluated wardrobe meshes. Overlap is not penetration depth."""
from math import isfinite
import bpy
from check_rig_deformation import surface


def audit(body, collection, frames, pairs=(("Skirt", "Sleeves"), ("Jacket", "Hair"),
                                         ("Sleeves", "Hair"), ("Skirt", "Shoes"),
                                         ("Streamer", "Sleeves"), ("Streamer", "Hair"))):
    scene = bpy.context.scene
    original = scene.frame_current, scene.frame_subframe
    rig = body.find_armature()
    objects = [o for o in collection.all_objects if o.get("wardrobe_part")]
    if not rig or not objects:
        raise ValueError("Expected a bound body and wardrobe")
    groups = {}
    for obj in objects:
        if obj.find_armature() != rig or not obj.data.polygons:
            raise ValueError(f"Missing binding or geometry on {obj.name}")
        groups.setdefault(obj["wardrobe_part"], []).append(obj)
        deform = {g.index for g in obj.vertex_groups if g.name in rig.data.bones
                  and rig.data.bones[g.name].use_deform}
        for v in obj.data.vertices:
            total = sum(g.weight for g in v.groups if g.group in deform)
            if not isfinite(total) or abs(total - 1) > 1e-5:
                raise ValueError(f"Invalid weight on {obj.name}[{v.index}]")
    results = []
    try:
        for f in frames:
            scene.frame_set(f)
            deps = bpy.context.evaluated_depsgraph_get()
            trees = {o: surface(o, deps) for o in [body, *objects]}
            row = {"frame": f, "body": {}, "layers": {}}
            for o in objects:
                count = len(trees[body].overlap(trees[o]))
                if count:
                    row["body"][o.name] = count
            for a, b in pairs:
                for x in groups.get(a, ()):
                    for y in groups.get(b, ()):
                        count = len(trees[x].overlap(trees[y]))
                        if count:
                            row["layers"][x.name+" / "+y.name] = count
            results.append(row)
    finally:
        scene.frame_set(original[0], subframe=original[1])
    if not results:
        raise ValueError("No frames checked")
    return {"parts": {k: len(v) for k, v in groups.items()}, "frames": results,
            "review_required": any(r["body"] or r["layers"] for r in results)}
