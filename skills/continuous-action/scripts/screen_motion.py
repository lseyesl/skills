"""Read-only evaluated mesh measurements in the active camera, independent of rig type."""
import math

import bpy
from bpy_extras.object_utils import world_to_camera_view


def bounds(scene, name):
    ob = scene.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
    if ob.type != "MESH" or ob.hide_render or not ob.data.vertices:
        raise ValueError("Missing visible mesh: " + name)
    matrix = ob.matrix_world
    points = [world_to_camera_view(scene, scene.camera, matrix @ v.co) for v in ob.data.vertices]
    if any(not all(map(math.isfinite, p)) or p.z <= 0 for p in points):
        raise ValueError("Geometry behind camera")
    scale = scene.render.resolution_percentage / 100
    return [
        min(p.x for p in points) * scene.render.resolution_x * scale,
        max(p.x for p in points) * scene.render.resolution_x * scale,
        min(p.y for p in points) * scene.render.resolution_y * scale,
        max(p.y for p in points) * scene.render.resolution_y * scale,
    ]


def audit(plan):
    scene = bpy.context.scene
    first, last = plan["frames"]
    if not scene.frame_start <= first < last <= scene.frame_end:
        raise ValueError("Invalid review window")
    index = {"x": 0, "y": 2}[plan["axis"]]
    rows = []
    original = scene.frame_current, scene.frame_subframe
    try:
        for f in range(first, last+1):
            scene.frame_set(f)
            if not scene.camera or scene.camera.data.type not in ("ORTHO","PERSP") or scene.render.use_border:
                raise ValueError("Need a full-frame orthographic or perspective camera")
            a, b = [bounds(scene, plan[k]) for k in ("subject", "reference")]
            gap = max(a[index]-b[index+1], b[index]-a[index+1])
            center = (a[index]+a[index+1])/2
            w, h = [getattr(scene.render, "resolution_"+axis)*scene.render.resolution_percentage/100
                    for axis in "xy"]
            clipped = any(x<0 or X>w or y<0 or Y>h for x,X,y,Y in (a,b))
            rows.append(dict(frame=f, gap_px=gap, center_px=center, clipped=clipped))
    finally:
        scene.frame_set(original[0], subframe=original[1])
    span = max(r["center_px"] for r in rows)-min(r["center_px"] for r in rows)
    ok = span >= plan["span_px"] and all(r["gap_px"]>=plan["gap_px"] and not r["clipped"] for r in rows)
    return dict(status="PASS" if ok else "REVISE", samples=rows, span_px=span,
                min_gap_px=min(r["gap_px"] for r in rows), visual_review="pending")
