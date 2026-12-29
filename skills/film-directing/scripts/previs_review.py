"""Event-based director review. No Blender dependency for comparison."""
import hashlib
import json
import math
from statistics import mean
from itertools import groupby
from pathlib import Path

import previs_plan as pp

# The focus selects diagnostic measurements, never a universal quality score.
FOCUS = {
    "reaction": ("height", "visible", "margin"),
    "alignment": ("height", "visible", "separation"),
    "chase": ("body", "speed", "separation"),
    "contact": ("visible", "separation", "margin"),
    "reveal": ("visible", "margin"),
    "match": ("height", "margin", "speed"),
    "product": ("width", "separation", "margin"),
    "gesture": ("visible", "separation", "margin"),
}
PAIRED = {"separation"}
METRICS = set().union(*FOCUS.values())


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def validate_events(p, events):
    pp.validate(p)
    ids = set()
    regions = set()
    for obj in p["objects"]:
        name = obj["id"]
        if obj["kind"] == "actor":
            regions.update(name+"."+s for s in ("head", "handR", "handL", "chest"))
        else:
            regions.add(name)
    pp.require(isinstance(events, list) and events, "Missing events")
    for e in events:
        pp.fields(e, "id focus start peak end target purpose", "other rules")
        pp.identifier(e["id"])
        pp.require(e["id"] not in ids and e["focus"] in FOCUS and
                   isinstance(e["purpose"], str) and e["purpose"].strip(), "Event identity")
        ids.add(e["id"])
        pp.require(all(type(e[k]) is int for k in ("start","peak","end")) and
                   0 <= e["start"] <= e["peak"] < e["end"] <= p["frames"], "Event timing")
        pp.require(e["target"] in regions and
                   ("other" not in e or e["other"] in regions and e["other"] != e["target"]), "Region")
        for rule in e.get("rules", []):
            pp.fields(rule, "metric op value level")
            metric = rule["metric"]
            pp.require(metric in METRICS and rule["op"] in ("min","max") and
                       rule["level"] in ("hard","review"), "Rule")
            pp.require(metric not in PAIRED or "other" in e, "Need two regions")
            pp.require(metric != "body" or e["target"].endswith(".chest"), "Need chest")
            pp.vector([rule["value"]], 1)


def longest(flags):
    return max((sum(1 for _ in seq) for flag, seq in groupby(flags) if flag), default=0)


def summarize(e, rows):
    bad = []
    for rule in e.get("rules", []):
        missing, failed = [], []
        for r in rows:
            v = r[rule["metric"]]
            if v is None:
                missing.append(r["frame"])
            elif (v < rule["value"] if rule["op"] == "min" else v > rule["value"]):
                failed.append(r["frame"])
        bad.append(dict(**rule, failed=failed, unknown=missing))
    metrics = {}
    for key in sorted(METRICS):
        vs = [r[key] for r in rows if r[key] is not None]
        if vs:
            metrics[key] = dict(mean=round(mean(vs),3), min=min(vs), max=max(vs))
    return dict(event=e, metrics=metrics, rules=bad, longest_hidden=longest(
        r["visible"] == 0 for r in rows), checkpoints=[rows[i] for i in
        sorted({0, e["peak"]-e["start"], len(rows)-1})], frames=rows)


def hard_errors(report):
    errors = []
    for e in report["events"]:
        for rule in e["rules"]:
            if rule["level"] == "hard" and (rule["failed"] or rule["unknown"]):
                errors.append([e["event"]["id"], rule["metric"]])
    return errors


def camera_diff(a,b):
    pp.validate(a)
    pp.validate(b)
    pp.require(pp.stage_id(a) == pp.stage_id(b), "Stage changed")
    return [i for i in range(a["frames"]) if pp.camera(a,i)[1:] != pp.camera(b,i)[1:]]


def decide(a, b, old, new, allowed, preferred, reason):
    """Return an auditable recommendation. Never overwrite the board or source take."""
    changed = camera_diff(a,b)
    pp.require(preferred in ("candidate","original","uncertain") and reason.strip(), "Review required")
    for p,r in ((a,old),(b,new)):
        pp.require(fingerprint(p) == r["plan"] and r["stage"] == pp.stage_id(p), "Stale plan")
        validate_events(p, [x["event"] for x in r["events"]])
    pp.require([x["event"] for x in old["events"]] == [x["event"] for x in new["events"]], "Intent changed")
    start,end = allowed
    pp.require(type(start) is type(end) is int and 0 <= start < end <= a["frames"], "Repair window")
    outside = [i for i in changed if not start <= i < end]
    original, candidate = hard_errors(old),hard_errors(new)
    if outside or candidate:
        selected = "unresolved" if original else "original"
    elif original:
        selected = "candidate" if preferred == "candidate" else "unresolved"
    else:
        selected = "candidate" if changed and preferred == "candidate" else "original"
    return dict(selected=selected, changed=changed, outside=outside, original_errors=original,
                candidate_errors=candidate, reason=reason, preferred=preferred, allowed=allowed,
                plans=[old["plan"],new["plan"]])


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("original",type=Path)
    cli.add_argument("candidate",type=Path)
    cli.add_argument("--window",type=int,nargs=2,required=True)
    cli.add_argument("--prefer",required=True)
    cli.add_argument("--reason",required=True)
    args=cli.parse_args()
    def load(name):
        return [json.loads((d/name).read_text(encoding="utf-8")) for d in (args.original,args.candidate)]
    print(json.dumps(decide(*load("plan.json"),*load("review.json"),args.window,args.prefer,args.reason),
                     ensure_ascii=False,indent=2))
