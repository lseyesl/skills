"""Real V4 integration tests. Use factory Blender on a generated Body fixture."""
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from wardrobe_build import build
from wardrobe_checks import audit


def snapshot():
    obj = bpy.data.objects["Body"]
    mesh = obj.data
    rig = obj.find_armature()
    bones = {b.name: (b.parent.name if b.parent else None, b.use_deform,
                      tuple(b.head_local), tuple(b.tail_local), tuple(map(tuple, b.matrix_local)))
             for b in rig.data.bones}
    action = rig.animation_data.action
    return {
        "geometry": ([tuple(v.co) for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons]),
        "uv": [[tuple(loop.uv) for loop in layer.data] for layer in mesh.uv_layers],
        "weights": [[(obj.vertex_groups[g.group].name, g.weight) for g in v.groups] for v in mesh.vertices],
        "bones": bones,
        "drivers": [(d.data_path, d.array_index, d.driver.expression) for d in rig.animation_data.drivers],
        "animation": [(c.data_path, c.array_index, [tuple(k.co) for k in c.keyframe_points])
                      for c in action.fcurves] if action else [],
    }


def compare(before, after, *, keep_animation=True):
    for key, value in before.items():
        if key == "bones":
            assert len(value) == 92
            for name, (parent, deform, *coords) in value.items():
                p, d, *updated = after[key][name]
                assert (p, d) == (parent, deform)
                for a, b in zip(coords, updated):
                    for x, y in zip(a, b):
                        if isinstance(x, tuple):
                            assert max(abs(i-j) for i, j in zip(x, y)) < 1e-5, name
                        else:
                            assert abs(x-y) < 1e-6, name
        elif key != "animation" or keep_animation:
            assert value == after[key], key


def check_jacket(kit):
    """Require a V opening and matching, weighted seam loops on both sides."""
    wrap = kit.parts["Jacket"].objects["Wrap"]
    def vertex_key(obj, v):
        return (tuple(round(c, 6) for c in v.co),
                tuple(sorted((obj.vertex_groups[g.group].name, round(g.weight, 6)) for g in v.groups)))

    body = {vertex_key(wrap, v) for v in wrap.data.vertices}
    for side in ("left", "right"):
        sleeve = kit.parts["Sleeves"].objects["Bell sleeve " + side]
        rim = {vertex_key(sleeve, v) for v in sleeve.data.vertices[:24]}
        assert len(rim) == 24 and rim <= body, "Detached or differently weighted sleeve"
    points = [v.co for v in wrap.data.vertices]
    centre = max(p.z for p in points if abs(p.x) < 1e-5 and p.y < 0)
    assert max(p.z for p in points) - centre > .05*kit.s, "Closed high neckline"


def regression():
    scene = bpy.context.scene
    before = snapshot()
    kit = build(bpy.data.objects["Body"], bpy.data.objects["GNM Rig"])
    compare(before, snapshot())
    check_jacket(kit)
    for name in ("waist", "chest"):
        height = kit.fit.levels[name]
        ring = [v.co.x for v in bpy.data.objects["Wrap"].data.vertices if abs(v.co.z-height) < 1e-6]
        width = np.ptp(kit.fit.section(name)[:, 0])
        extra = (max(ring)-min(ring)-width)/kit.s
        assert .010 < extra < .022, (name, extra)
    assert all(kit.fit.report()["sections"][k]["perimeter"] > 0 for k in kit.fit.levels)
    assert not set(kit.fit.indices("left_foot")) & set(kit.fit.indices("right_foot"))
    assert len(bpy.data.objects["Knife pleats"].data.vertices) == 56*7
    assert len(bpy.data.objects["Wrap"].vertex_groups) == 2
    scene.frame_set(1, subframe=.5)
    result = audit(kit.body, kit.root, [1, 2])
    assert len(result["frames"]) == 2 and result["review_required"]
    sleeves = kit.parts["Sleeves"].objects
    assert len([o for o in sleeves if o.name.startswith("Cuff ")]) == 4
    for side in ("left", "right"):
        assert "Cape fold "+side in sleeves and "Turnback "+side in sleeves
        sleeve = sleeves["Bell sleeve "+side]
        assert min(v.co.z for v in sleeve.data.vertices) < kit.anchors(side+"_hand")[2] - .5*kit.s
    for row in result["frames"]:
        assert not any(n.startswith(("Cuff ", "Bell sleeve ")) for n in row["body"]), row
    assert "Central fold" in kit.parts["Skirt"].objects
    assert "Moon inlay" in kit.parts["Jewellery"].objects
    assert len(kit.parts["Streamer"].objects) == 2
    assert scene.frame_current_final == 1.5
    wrap = bpy.data.objects["Wrap"]
    for group in wrap.vertex_groups:
        group.remove([0])
    try:
        audit(kit.body, kit.root, [1])
    except ValueError as error:
        assert "Invalid weight on Wrap" in str(error)
    else:
        raise AssertionError("Unweighted garment accepted")
    print("WARDROBE_OK", result["parts"])


if __name__ == "__main__":
    regression()
