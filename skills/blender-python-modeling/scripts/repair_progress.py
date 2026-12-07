"""Read the persisted repair checkpoint and check it against final delivery."""

import argparse
import json
from pathlib import Path

from reference_preparation import _file


PHASES = {"triage", "edit", "verify", "final_review", "blocked", "complete"}
OPEN_STATES = {"edit", "verify", "needs_evidence", "blocked"}


def _text(record, key):
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Repair progress requires {key}")
    return value


def read_progress(path):
    """Return the record and a safe next phase, including interrupted saves."""
    path = Path(path).resolve()
    base = path.parent
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise ValueError(f"Restore legacy repair progress using the current template: {path}")
    task_id = _text(record, "task_id")
    phase = _text(record, "phase")
    _text(record, "next_action")
    if phase not in PHASES:
        raise ValueError(f"Unknown repair phase: {phase}")
    plan_path, _ = _file(record.get("plan"), base)
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    if plan.get("task_id") not in (None, task_id):
        raise ValueError("Repair progress and modeling plan have different task IDs")
    for field in ("difference_list", "baseline"):
        _file(record.get(field), base)
    if record.get("verified_baseline") is not None:
        _file(record["verified_baseline"], base)

    items = record.get("open_items")
    if not isinstance(items, list):
        raise ValueError("Repair progress requires an explicit open_items list")
    ids = set()
    for item in items:
        item_id = _text(item, "id")
        if item_id in ids or item.get("state") not in OPEN_STATES:
            raise ValueError(f"Duplicate or invalid open repair item: {item_id}")
        _text(item, "finding")
        ids.add(item_id)
    active = record.get("active_item")
    if phase in ("edit", "verify") and active not in ids:
        raise ValueError("The active edit or verification must refer to an open repair item")
    if phase in ("final_review", "complete") and (ids or active is not None):
        raise ValueError("Required repair items remain open: " + ", ".join(sorted(ids)))

    candidate = record.get("candidate")
    if candidate is not None:
        if phase in ("final_review", "complete"):
            raise ValueError("Resolve the pending repair candidate before final review")
        candidate_path = (base / _text(candidate, "path")).resolve()
        if candidate.get("sha256") is None:
            if phase != "edit":
                raise ValueError("Record the candidate hash before leaving edit")
            if candidate_path.is_file() and candidate_path.stat().st_size:
                phase = "verify"
        else:
            _file(candidate, base)
            if phase == "edit":
                phase = "verify"
    elif phase == "verify":
        raise ValueError("Verification requires a saved candidate")
    check = record.get("last_check")
    if check is not None:
        _text(check, "scope")
        _file(check.get("model"), base)
        _file(check.get("evidence"), base)
        if check.get("result") not in {"passed", "partial", "failed", "needs_evidence"}:
            raise ValueError("Invalid last_check result")
    return record, phase


def check_delivery_progress(bundle, review_dir, ledger_path, task_id, model, digest):
    """Enforce the live task checkpoint when a repair workflow is present."""
    siblings = {p.resolve() for folder in (ledger_path.resolve().parent, review_dir, Path(model).parent)
                if (p := folder / "repair-loop.json").exists()}
    if "repair_loop" in bundle:
        path, _ = _file(bundle["repair_loop"], review_dir)
        path = Path(path)
        if siblings - {path}:
            raise ValueError("Conflicting repair progress records; bind the current task checkpoint")
    elif not siblings:
        return
    elif len(siblings) == 1:
        path = siblings.pop()
    else:
        raise ValueError("Conflicting repair progress records beside final evidence")

    record, phase = read_progress(path)
    if record["task_id"] != task_id:
        raise ValueError("Repair progress belongs to a different task")
    if record["open_items"] or phase not in ("final_review", "complete"):
        unresolved = ", ".join(item["id"] for item in record["open_items"])
        raise ValueError(f"Continue repair before final delivery ({phase}): {unresolved}")
    last = record.get("last_check")
    if not last or last.get("result") != "passed" or last.get("scope") != "export_readback" or (
            _file(last["model"], path.parent) != (model, digest)):
        raise ValueError("Record a passed export readback for the actual delivery model in repair progress")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("progress", type=Path)
    args = parser.parse_args()
    try:
        record, phase = read_progress(args.progress)
    except (ValueError, RuntimeError, OSError, TypeError, AttributeError) as exc:
        parser.exit(2, f"Repair progress: {exc}\n")
    action = record["next_action"]
    if phase != record["phase"]:
        action = "Reopen and verify the saved candidate for the active item before editing."
    print(json.dumps({"phase": phase, "active_item": record.get("active_item"),
                      "next_action": action}, ensure_ascii=False))


if __name__ == "__main__":
    main()
