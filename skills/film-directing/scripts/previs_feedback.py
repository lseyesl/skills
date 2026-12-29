"""Attach event checks and video motion evidence to an existing D2 take."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import previs_review as review
import previs_motion as motion


def audit(folder, spec, blender="blender"):
    folder = folder.resolve()
    spec = spec.resolve()
    events = json.loads(spec.read_text(encoding="utf-8"))
    plan = json.loads((folder/"plan.json").read_text(encoding="utf-8"))
    review.validate_events(plan, events)
    if any((folder/name).exists() for name in ("review.json", "motion.json", "feedback.json")):
        raise FileExistsError("Use a fresh take folder to preserve the previous review")
    m = motion.analyze(folder)
    script = Path(__file__).with_name("previs_inspect.py").resolve()
    # Inspect an isolated copy of the event contract to bind the report to this request.
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp)/"events.json"
        copy.write_text(json.dumps(events), encoding="utf-8")
        subprocess.run([blender, "-b", "--factory-startup", "--disable-autoexec", "-t", "4",
                        "--python-exit-code", "1", "-P", str(script), "--", str(folder), str(copy)],
                       check=True)
    report = json.loads((folder/"review.json").read_text(encoding="utf-8"))
    review.pp.require(report["stage"] == m["stage"] and report["plan"] == review.fingerprint(plan),
                      "Review inputs changed")
    feedback = []
    for r in report["events"]:
        e = r["event"]
        window = m["frames"][e["start"]:e["end"]]
        moving = [v for v in window if not v["cut"] and v["frame"]]
        feedback.append(dict(id=e["id"], purpose=e["purpose"], peak=e["peak"],
                             priority={k:r["metrics"].get(k) for k in review.FOCUS[e["focus"]]},
                             longest_hidden=r["longest_hidden"], rules=r["rules"],
                             cuts=[v["frame"] for v in window if v["cut"]],
                             largest_change=max(moving,key=lambda v:v["luma_delta"],default=None),
                             checkpoints=r["checkpoints"]))
    for name, data in (("motion",m),("feedback",dict(video=m["video"],events=feedback,
                                                    hard_errors=review.hard_errors(report)))):
        with (folder/(name+".json")).open("x",encoding="utf-8") as stream:
            json.dump(data,stream,ensure_ascii=False,indent=2)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("events",type=Path)
    cli.add_argument("--blender",default="blender")
    args=cli.parse_args()
    audit(args.folder,args.events,args.blender)
