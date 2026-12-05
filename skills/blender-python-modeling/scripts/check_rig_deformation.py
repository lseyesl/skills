"""Measure declared rig sections, weight regions and layer clearance in Blender."""

import argparse
from collections import deque
from html import escape
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def vector(values):
    if len(values) != 3 or not all(math.isfinite(v) for v in values):
        raise ValueError("Expected a finite 3D vector")
    return Vector(values)


def direction(values):
    axis = vector(values)
    if axis.length < 1e-8:
        raise ValueError("Expected a nonzero direction")
    return axis.normalized()


def positive(value):
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Expected a positive finite value")
    return value


def axes(horizontal, vertical):
    u, v = direction(horizontal), direction(vertical)
    if abs(u.dot(v)) > 1e-5:
        raise ValueError("Projection axes must be perpendicular")
    return u, v


def object_in_scene(name, kind):
    obj = bpy.context.scene.objects.get(name)
    if obj is None or obj.type != kind:
        raise ValueError(f"Expected {kind} object in the active scene: {name}")
    return obj


def result(spec, status, reason, **details):
    return {
        "id": spec["id"],
        "side": spec.get("side", "center"),
        "status": status,
        "reason": reason,
        **details,
    }


def component(mesh, vertices, seeds):
    if not set(seeds) <= vertices:
        raise ValueError("Component seeds must belong to the declared weight region")
    neighbors = {v: [] for v in vertices}
    for edge in mesh.edges:
        a, b = edge.vertices
        if a in vertices and b in vertices:
            neighbors[a].append(b)
            neighbors[b].append(a)
    found = set(seeds)
    queue = deque(seeds)
    while queue:
        for neighbor in neighbors[queue.popleft()]:
            if neighbor not in found:
                found.add(neighbor)
                queue.append(neighbor)
    return found


def weight_region(spec, rig):
    obj = object_in_scene(spec["mesh"], "MESH")
    if not any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers):
        raise ValueError(f"{obj.name} has no modifier for {rig.name}")
    groups = {group.index: group.name for group in obj.vertex_groups}
    deform = {bone.name for bone in rig.data.bones if bone.use_deform}
    mask = spec["region_group"]
    forbidden = set(spec["forbidden_bones"])
    if mask not in obj.vertex_groups or mask in deform or not forbidden or not forbidden <= deform:
        raise ValueError("Weight check needs a non-deform mask and named forbidden deform bones")
    limit = spec["max_forbidden_weight"]
    if not 0 <= limit <= 1:
        raise ValueError("max_forbidden_weight must lie in [0, 1]")
    selected = {
        vert.index for vert in obj.data.vertices
        if any(groups[g.group] == mask and g.weight > 0 for g in vert.groups)
    }
    if spec.get("seeds"):
        selected = component(obj.data, selected, spec["seeds"])
    if not selected:
        return result(spec, "insufficient", "empty_weight_region", mesh=obj.name)
    findings = []
    for i in sorted(selected):
        vertex = obj.data.vertices[i]
        weights = {groups[g.group]: g.weight for g in vertex.groups if groups[g.group] in forbidden}
        total = sum(weights.values())
        if total > limit:
            findings.append({
                "vertex": i, "point": list(obj.matrix_world @ vertex.co),
                "weights": weights, "forbidden_weight": total,
            })
    return result(spec, "failed" if findings else "passed", "forbidden_weights",
                  mesh=obj.name, checked=len(selected), limit=limit, findings=findings)


def surface(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        if not mesh.loop_triangles:
            raise ValueError(f"Empty evaluated surface: {obj.name}")
        return BVHTree.FromPolygons(
            [evaluated.matrix_world @ v.co for v in mesh.vertices],
            [tuple(triangle.vertices) for triangle in mesh.loop_triangles],
            all_triangles=True,
        )
    finally:
        evaluated.to_mesh_clear()


def section_measurements(spec, matrix, length, mesh):
    limit = positive(spec["max_offset_ratio"])
    radius = positive(spec["search_radius"])
    local_directions = spec.get("directions", [[1, 0, 0], [0, 0, 1]])
    if len(local_directions) < 2:
        raise ValueError("Use at least two independent rays per section")
    rays = [direction(row) for row in local_directions]
    if any(abs(ray.y) > 1e-5 for ray in rays) or all(
        abs(rays[0].dot(ray)) > .9999 for ray in rays[1:]
    ):
        raise ValueError("Section directions must span the bone-local XZ plane")
    fractions = spec["fractions"]
    if not fractions or any(not 0 <= f <= 1 for f in fractions):
        raise ValueError("Provide section fractions in [0, 1]")
    for fraction in fractions:
        point = matrix @ Vector((0, fraction * length, 0))
        for direction_index, ray in enumerate(rays):
            axis = (matrix.to_3x3() @ ray).normalized()
            hits = [mesh.ray_cast(point, axis * sign, radius) for sign in (-1, 1)]
            crossings = [list(hit[0]) if hit[0] is not None else None for hit in hits]
            details = dict(bone=spec["bone"], fraction=fraction, direction=direction_index,
                           point=list(point), crossings=crossings)
            # A ray starting inside consistently oriented skin exits in each direction.
            entering = any(
                hit[0] is not None and hit[1].dot(axis * sign) < -1e-5
                for hit, sign in zip(hits, (-1, 1))
            )
            if entering:
                yield result(spec, "failed", "axis_outside_surface", **details)
            elif None in crossings or any(
                hit[1].dot(axis * sign) <= 1e-5 for hit, sign in zip(hits, (-1, 1))
            ):
                yield result(spec, "insufficient", "missing_or_tangent_section", **details)
            else:
                low, high = (hit[3] for hit in hits)
                offset = abs(high - low) * .5
                radius_at_section = (low + high) * .5
                if radius_at_section < 1e-8:
                    yield result(spec, "insufficient", "degenerate_section", **details)
                    continue
                ratio = offset / radius_at_section
                yield result(spec, "failed" if ratio > limit else "passed", "section_offset",
                             midpoint=list(point + axis * ((high - low) * .5)),
                             offset=offset, radius_at_section=radius_at_section,
                             offset_ratio=ratio, limit=limit, **details)


def joint_target(spec, matrix, length):
    point = matrix @ Vector((0, 0 if spec.get("end", "head") == "head" else length, 0))
    target = vector(spec["point"])
    limit = positive(spec["max_error"])
    error = (point - target).length
    return result(spec, "failed" if error > limit else "passed", "joint_target",
                  bone=spec["bone"], point=list(point), target=list(target), error=error, limit=limit)


def layer_measurement(spec, inner, outer):
    u, v = axes(*spec["axes"])
    towards_viewer = u.cross(v)
    center = vector(spec["center"])
    width, height = map(positive, spec["size"])
    depth = positive(spec["depth"])
    nx, ny = spec["grid"]
    if any(type(n) is not int or n < 1 for n in (nx, ny)):
        raise ValueError("Layer grid dimensions must be positive integers")
    limit = positive(spec["max_penetration"])
    min_coverage = spec["min_overlap_samples"]
    if type(min_coverage) is not int or not 1 <= min_coverage <= nx * ny:
        raise ValueError("min_overlap_samples must be within the declared grid")
    findings = []
    paired = 0
    unpaired_inner = 0
    for iy in range(ny):
        for ix in range(nx):
            origin = (center + u * width * ((ix + .5) / nx - .5)
                      + v * height * ((iy + .5) / ny - .5) + towards_viewer * depth)
            inner_point, _, _, inner_at = inner.ray_cast(origin, -towards_viewer, depth * 2)
            outer_point, _, _, outer_at = outer.ray_cast(origin, -towards_viewer, depth * 2)
            if inner_point is None:
                continue
            if outer_point is None:
                unpaired_inner += 1
                if spec.get("require_cover", False):
                    findings.append({"cell": [ix, iy], "point": list(inner_point), "reason": "no_outer_hit"})
                continue
            paired += 1
            if outer_at - inner_at > limit:
                findings.append({
                    "cell": [ix, iy], "point": list(inner_point), "outer_point": list(outer_point),
                    "reason": "inner_in_front", "penetration": outer_at - inner_at,
                })
    status = "failed" if findings else "insufficient" if paired < min_coverage else "passed"
    return result(spec, status, "layer_depth", grid=spec["grid"], paired=paired,
                  unpaired_inner=unpaired_inner, required_overlap=min_coverage, limit=limit,
                  inner=spec["inner"], outer=spec["outer"], findings=findings)


def render_markers(path, rows, view, frame):
    u, v = axes(*view)
    dots, strokes = [], []
    for row in rows:
        color = {"passed": "#669cba", "failed": "#d33a32", "insufficient": "#a06c14"}[row["status"]]
        label = f'{row["id"]} / {row["side"]} / {row["reason"]}'
        points = [p for p in row.get("crossings", []) if p is not None]
        if len(points) == 2:
            strokes.append((points[0], points[1], "#a7adb4"))
        if "point" in row:
            dots.append((row["point"], color, label))
            endpoint = row.get("midpoint", row.get("target"))
            if endpoint is not None:
                strokes.append((row["point"], endpoint, color))
        dots.extend(
            (detail["point"], color, f'{label} / {detail.get("vertex", detail.get("cell"))}')
            for detail in row.get("findings", [])
        )
    locations = [point for point, _, _ in dots]
    locations.extend(p for a, b, _ in strokes for p in (a, b))
    if not locations:
        return False

    def projection(point):
        point = vector(point)
        return point.dot(u), -point.dot(v)

    projected = list(map(projection, locations))
    left, top = map(min, zip(*projected))
    right, bottom = map(max, zip(*projected))
    scale = min(830 / max(right - left, 1e-6), 415 / max(bottom - top, 1e-6))

    def pixel(point):
        x, y = projection(point)
        return 35 + scale * (x - left), 66 + scale * (y - top)

    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="520">',
             '<rect width="900" height="520" fill="white"/>',
             f'<text x="28" y="28" font-size="17">Frame {escape(str(frame))} | Measured points</text>',
             '<text x="28" y="49" font-size="13">Blue: within limit | Red: failed | Ochre: insufficient</text>']
    for a, b, color in strokes:
        x1, y1 = pixel(a)
        x2, y2 = pixel(b)
        parts.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{color}"/>')
    for point, color, label in dots:
        x, y = pixel(point)
        parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{color}">'
                     f'<title>{escape(label)}</title></circle>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")
    return True


def inspect(config, output):
    output.mkdir(parents=True, exist_ok=True)
    rig = object_in_scene(config["rig"], "ARMATURE")
    scene = bpy.context.scene
    if config["pose"] not in {"REST", "POSE"}:
        raise ValueError("pose must be REST or POSE")
    first, last = config["frames"]
    if type(first) is not int or type(last) is not int or first > last:
        raise ValueError("frames must be an inclusive increasing integer range")
    sections = config.get("sections", [])
    layers = config.get("layers", [])
    targets = config.get("joint_targets", [])
    weights = config.get("weights", [])
    specs = sections + layers + targets + weights
    ids = [spec["id"] for spec in specs]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Use a unique id for every check")
    if targets and (config["pose"] != "REST" or first != last):
        raise ValueError("World-space joint_targets require a single REST frame")
    if any(spec.get("end", "head") not in {"head", "tail"} for spec in targets):
        raise ValueError("Joint target end must be head or tail")
    saved_frame, saved_subframe, saved_pose = scene.frame_current, scene.frame_subframe, rig.data.pose_position
    frames = []
    weight_rows = []
    try:
        rig.data.pose_position = config["pose"]
        for frame in range(first, last + 1):
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            eval_rig = rig.evaluated_get(depsgraph)
            meshes = {}

            def tree(name):
                if name not in meshes:
                    meshes[name] = surface(object_in_scene(name, "MESH"), depsgraph)
                return meshes[name]

            def bone_frame(spec):
                bone = eval_rig.pose.bones[spec["bone"]]
                local = bone.bone.matrix_local if config["pose"] == "REST" else bone.matrix
                return eval_rig.matrix_world @ local, bone.bone.length

            rows = [joint_target(spec, *bone_frame(spec)) for spec in targets]
            for spec in sections:
                rows.extend(section_measurements(spec, *bone_frame(spec), tree(spec["mesh"])))
            for spec in layers:
                rows.append(layer_measurement(spec, tree(spec["inner"]), tree(spec["outer"])))
            if frame == first:
                weight_rows = [weight_region(spec, rig) for spec in weights]
            diagrams = []
            if any(row["status"] != "passed" for row in rows):
                for i, view in enumerate(config.get("views", [[[1, 0, 0], [0, 0, 1]]])):
                    diagram = output / f"frame-{frame}-view-{i + 1}.svg"
                    if render_markers(diagram, rows, view, frame):
                        diagrams.append(diagram.name)
            frames.append({"frame": frame, "checks": rows, "diagrams": diagrams})
    finally:
        rig.data.pose_position = saved_pose
        scene.frame_set(saved_frame, subframe=saved_subframe)
    weight_diagrams = []
    if any(row["status"] != "passed" for row in weight_rows):
        for i, view in enumerate(config.get("views", [[[1, 0, 0], [0, 0, 1]]])):
            diagram = output / f"source-weights-view-{i + 1}.svg"
            if render_markers(diagram, weight_rows, view, "source mesh"):
                weight_diagrams.append(diagram.name)
    all_rows = weight_rows + [row for frame in frames for row in frame["checks"]]
    counts = {key: sum(row["status"] == key for row in all_rows)
              for key in ("passed", "failed", "insufficient")}
    report = {"rig": rig.name, "pose": config["pose"], "scene": scene.name,
              "source": bpy.data.filepath, "config": config, "counts": counts,
              "weight_checks": weight_rows, "weight_diagrams": weight_diagrams, "frames": frames}
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--fail-on-findings", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    report = inspect(json.loads(args.config.read_text(encoding="utf-8")), args.output)
    print(json.dumps(report["counts"]))
    if args.fail_on_findings and (report["counts"]["failed"] or report["counts"]["insufficient"]):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
