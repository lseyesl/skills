"""Append stage evidence for a 3D character shot and revalidate before delivery."""

import argparse
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from take_evidence import check_take, sha

STAGES = ("board", "host", "motion", "take", "review")


def file(root, name):
    p = (root / name).resolve()
    if Path(name).is_absolute() or not p.is_relative_to(root) or not p.is_file() or not p.stat().st_size:
        raise ValueError("Need nonempty project file: " + name)
    return p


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
        or type(log.get("screen", False)) is not bool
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
            check_take(paths, frames, log["wave"], log.get("screen", False))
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
    profile = p.add_mutually_exclusive_group()
    profile.add_argument("--screen", action="store_true", help="Require a screen-space measurement")
    profile.add_argument("--wave", action="store_true", help="Stationary wave including both foot locks")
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
        if a.shot or a.frames or a.wave or a.screen:
            p.error("Set shot identity only when creating the ledger")
    elif a.shot and a.frames:
        log = dict(shot=a.shot, frames=a.frames, wave=a.wave, screen=a.screen, steps=[])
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
