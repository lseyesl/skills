"""Validate bound measurement reports without executing the project or importing Blender."""

import hashlib
import json
import math


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1048576), b""):
            h.update(part)
    return h.hexdigest()


def check_samples(plan, report, frames):
    ids = [spec["id"] for spec in plan["checks"]]
    if len(ids) != len(set(ids)) or set(ids) != set(report["checks"]):
        raise ValueError("Unexpected measurement set")
    for spec in plan["checks"]:
        row = report["checks"][spec["id"]]
        if row["status"] != "PASS":
            raise ValueError("Failed measurement")
        a, b = spec["frames"]
        sub = spec.get("substeps", 1)
        if (
            any(type(n) is not int for n in (a, b, sub))
            or not 1 <= sub <= 64
            or not frames[0] <= a <= b <= frames[1]
        ):
            raise ValueError("Invalid measurement coverage")
        kind, mode = spec.get("kind"), spec.get("mode")
        start, end = a * sub, b * sub
        samples = row.get("measures")
        if kind == "control" and mode in ("lock", "step", "match") and a < b:
            start = end if mode == "match" else start + 1
        elif kind == "contact":
            samples = row["evaluated_samples"]
            if row["findings"] or row["missing"]:
                raise ValueError("Unverified contact")
        elif kind != "layers" or mode not in ("closed", "intersection") or row["mode"] != mode:
            raise ValueError("Unsupported measurement")
        if not isinstance(samples, list) or len(samples) != end - start + 1:
            raise ValueError("Incomplete sample window")
        for i, item in enumerate(samples, start):
            if item["frame"] != i / sub:
                raise ValueError("Wrong sample frame")
            if kind == "contact":
                if item["contact_id"] != spec["id"] or "min_clearance_m" not in item:
                    raise ValueError("Wrong contact")
            elif item["failed"] is not False:
                raise ValueError("Failed sample")
            if kind == "control" and (
                not 0 <= item["distance_m"] <= spec["distance_m"]
                or not 0 <= item["degrees"] <= spec["degrees"]
            ):
                raise ValueError("Control outside tolerance")
            if kind == "layers" and (item["intersections"] or (mode == "closed" and item["buried"])):
                raise ValueError("Layer collision")


def check_camera(files, scene, frames, wave):
    camera = json.loads(files["camera"].read_text())
    recipe = json.loads(files["fit"].read_text())
    if wave:
        _, first, last, _ = recipe["wave"]
        coordinate = "palm_x"
    else:
        first, last = recipe["frames"]
        if recipe["axis"] not in ("x", "y") or "wave" in recipe:
            raise ValueError("Invalid screen plan")
        coordinate = "center_px"
    samples = camera["samples"]
    if (
        camera["status"] != "PASS"
        or camera["scene_sha256"] != scene
        or camera["plan_sha256"] != sha(files["fit"])
        or not frames[0] <= first < last <= frames[1]
        or [r["frame"] for r in samples] != list(range(first, last + 1))
        or not all(
            r["clipped"] is False
            and math.isfinite(r[coordinate])
            and math.isfinite(r["gap_px"])
            and r["gap_px"] >= recipe["gap_px"] > 0
            for r in samples
        )
        or not max(r[coordinate] for r in samples) - min(r[coordinate] for r in samples) >= recipe["span_px"] > 0
    ):
        raise ValueError("Missing or failed camera check")
    return recipe


def check_stance(plan, recipe, frames):
    feet = {recipe.get("mapping", {}).get(k, k) for k in ("LeftFoot", "RightFoot")}
    for spec in plan["checks"]:
        if (
            spec.get("mode") == "lock"
            and spec.get("armature") == recipe["armature"]
            and spec["frames"] == frames
        ):
            feet.discard(spec["bone"])
    if feet:
        raise ValueError("Missing full-shot foot checks")


def check_take(files, frames, wave, screen=False):
    scene = sha(files["scene"])
    plan, report = [json.loads(files[k].read_text()) for k in ("plan", "report")]
    if (
        report.get("scene_sha256") != scene
        or report.get("plan_sha256") != sha(files["plan"])
        or report.get("status") != "PASS"
        or not plan["checks"]
    ):
        raise ValueError("Missing, failed or stale measurements")
    check_samples(plan, report, frames)
    if screen or wave or "fit" in files or "camera" in files:
        if not {"fit", "camera"}.issubset(files):
            raise ValueError("Need both camera plan and camera report")
        recipe = check_camera(files, scene, frames, wave)
        if wave:
            check_stance(plan, recipe, frames)
