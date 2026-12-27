"""Audit screen-space motion. Only --fit modifies a copy of a stationary FK wave."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
sys.path.insert(0, str(Path(__file__).resolve().parent))
from screen_motion import audit


def digest(path):
    with path.open("rb") as stream:
        return (
            hashlib.file_digest(stream, "sha256").hexdigest()
            if hasattr(hashlib, "file_digest")
            else hashlib.sha256(stream.read()).hexdigest()
        )


def screen_plan(plan):
    if "wave" not in plan:
        if plan.get("axis") not in ("x","y") or len(plan["frames"])!=2:
            raise ValueError("Specify an axis and two frame numbers")
        return plan
    if "frames" in plan or len(plan["wave"])!=4 or sorted(set(plan["wave"]))!=plan["wave"]:
        raise ValueError("Expected a single four-frame wave interval")
    return dict(subject=plan["palm"], reference=plan["face"], axis="x",
                frames=plan["wave"][1:3], gap_px=plan["gap_px"], span_px=plan["span_px"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("--fit", type=Path)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if (
        args.report.suffix != ".json"
        or args.report.exists()
        or (args.fit and (args.fit.exists() or args.fit.suffix != ".blend"))
    ):
        p.error("Use new output paths")
    plan = json.loads(args.plan.read_text())
    check = screen_plan(plan)
    if any(type(f) is not int for f in plan.get("wave",check["frames"])):
        p.error("Use integer frame numbers")
    if not all(type(plan[k]) in (float,int) and math.isfinite(plan[k]) and plan[k]>0
               for k in ("span_px","gap_px")):
        p.error("Positive thresholds required")
    if not bpy.data.filepath:
        p.error("Reopen the saved scene before measuring")
    original = Path(bpy.data.filepath)
    calibration = None
    if args.fit:
        if "wave" not in plan:
            p.error("Only the stationary wave profile supports --fit")
        from wave_fit import fit
        calibration = fit(plan, args.fit.resolve())
        bpy.ops.wm.open_mainfile(filepath=str(args.fit.resolve()), use_scripts=False)
    result = audit(check)
    if "wave" in plan:
        for sample in result["samples"]:
            sample["palm_x"] = sample.pop("center_px")
    result.update(
        source_sha256=digest(original),
        scene_sha256=digest(Path(bpy.data.filepath)),
        plan_sha256=digest(args.plan),
        calibration=calibration,
    )
    with args.report.open("x") as out:
        json.dump(result, out, indent=2, allow_nan=False)
    if result["status"] != "PASS":
        raise ValueError("Review camera fit before delivery")
