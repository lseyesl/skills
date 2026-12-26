"""Append stage evidence for a 3D character shot and revalidate before delivery."""

import argparse
import hashlib
import json
import math
from pathlib import Path

STAGES = ("board", "host", "motion", "take", "review")


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1048576), b""):
            h.update(part)
    return h.hexdigest()


def file(root, name):
    p = (root / name).resolve()
    if Path(name).is_absolute() or not p.is_relative_to(root) or not p.is_file() or not p.stat().st_size:
        raise ValueError("Need nonempty project file: " + name)
    return p


def check_take(files, frames, wave):
    scene = sha(files["scene"])
    plan, report = [json.loads(files[k].read_text()) for k in ("plan", "report")]
    if (
        report.get("scene_sha256") != scene
        or report.get("plan_sha256") != sha(files["plan"])
        or report.get("status") != "PASS"
        or not plan["checks"]
    ):
        raise ValueError("Missing, failed or stale measurements")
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
    if not wave:
        return
    camera = json.loads(files["camera"].read_text())
    recipe = json.loads(files["fit"].read_text())
    _, first, last, _ = recipe["wave"]
    samples = camera["samples"]
    if (
        camera["status"] != "PASS"
        or camera["scene_sha256"] != scene
        or camera["plan_sha256"] != sha(files["fit"])
        or not frames[0] <= first < last <= frames[1]
        or [r["frame"] for r in samples] != list(range(first, last + 1))
        or not all(
            not r["clipped"]
            and math.isfinite(r["palm_x"])
            and math.isfinite(r["gap_px"])
            and r["gap_px"] >= recipe["gap_px"] > 0
            for r in samples
        )
        or not max(r["palm_x"] for r in samples) - min(r["palm_x"] for r in samples) >= recipe["span_px"] > 0
    ):
        raise ValueError("Missing or failed camera check")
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


def validate(root, log):
    steps = log["steps"]
    if len(steps) > len(STAGES) or [step["stage"] for step in steps] != list(STAGES[: len(steps)]):
        raise ValueError("Expected board, host, motion, take, review in order")
    frames = log["frames"]
    if (
        len(frames) != 2
        or not all(type(v) is int for v in frames)
        or frames[0] >= frames[1]
        or type(log["wave"]) is not bool
        or not log["shot"].strip()
    ):
        raise ValueError("Invalid shot or range")
    for step in steps:
        if not step["owner"].strip() or not step["note"].strip():
            raise ValueError("Record responsible role and observation")
        paths = {}
        for key, ref in step["files"].items():
            paths[key] = file(root, ref["path"])
            if sha(paths[key]) != ref["sha256"]:
                raise ValueError("Changed evidence: " + key)
        if "artifact" not in paths:
            raise ValueError("Missing stage output")
        if step["stage"] == "take":
            check_take(paths, frames, log["wave"])
            scene = paths["scene"]
        if step["stage"] == "review":
            review = json.loads(paths["artifact"].read_text())
            if (
                review["shot"] != log["shot"]
                or review["frames"] != frames
                or review["scene_sha256"] != sha(scene)
                or review["video_sha256"] != sha(paths["video"])
                or review["status"] != "PASS"
                or review["normal_speed"] is not True
            ):
                raise ValueError("Review must cover actual shot and playback")
            for topic in ("timing", "silhouette", "contact", "expression", "follow"):
                note = review[topic]
                if (
                    type(note["frame"]) is not int
                    or not frames[0] <= note["frame"] <= frames[1]
                    or not note["observation"].strip()
                ):
                    raise ValueError("Missing frame observation: " + topic)
    return len(steps) == len(STAGES)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger", type=Path)
    p.add_argument("--shot")
    p.add_argument("--frames", nargs=2, type=int)
    p.add_argument("--wave", action="store_true")
    p.add_argument("--stage", choices=STAGES)
    p.add_argument("--owner", default="")
    p.add_argument("--note", default="")
    p.add_argument("--file", action="append", default=[], metavar="ROLE=RELATIVE_PATH")
    a = p.parse_args()
    root = a.ledger.resolve().parent
    if a.ledger.suffix != ".json":
        p.error("Use a .json ledger")
    if a.ledger.exists():
        log = json.loads(a.ledger.read_text())
        if a.shot or a.frames or a.wave:
            p.error("Set shot identity only when creating the ledger")
    elif a.shot and a.frames:
        log = dict(shot=a.shot, frames=a.frames, wave=a.wave, steps=[])
    else:
        p.error("New shot needs --shot and --frames")
    if a.stage:
        refs = {}
        for arg in a.file:
            key, name = arg.split("=", 1)
            if key in refs:
                p.error("Duplicate evidence role")
            refs[key] = dict(path=name, sha256=sha(file(root, name)))
        log["steps"].append(dict(stage=a.stage, owner=a.owner, note=a.note, files=refs))
    complete = validate(root, log)
    if a.stage:
        tmp = a.ledger.with_suffix(".pending")
        with tmp.open("x") as f:
            json.dump(log, f, ensure_ascii=False, indent=2)
        tmp.replace(a.ledger)
    elif not complete:
        p.error("Incomplete handoff")
    print(json.dumps(dict(complete=complete, approval_granted=False)))


if __name__ == "__main__":
    main()
