"""Compare visible semantic parts inside registered foreground silhouettes."""

import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np

from check_regional_differences import clusters, outside_tolerance
from stage_guard import file_input
from difference_inputs import view_coverage
from interior_appearance import compare_appearance


UNKNOWN = 255
REFERENCE_COLOR = (210, 113, 17)
MODEL_COLOR = (52, 63, 222)
REPLACEMENT_COLOR = (170, 58, 142)


def read_labels(path, labels):
    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if image is None or image.ndim != 2 or image.dtype != np.uint8:
        raise ValueError(f"Expected a single-channel 8-bit label PNG: {path}")
    undeclared = (set(np.unique(image)) - {0, UNKNOWN, *labels}) if labels is not None else set()
    if undeclared:
        raise ValueError(f"Undeclared label IDs in {path}: {sorted(undeclared)}")
    return image


def interior(reference, candidate, margin):
    # Unknown labels still indicate foreground. Their pixels are filtered
    # separately, so uncertain annotations never create a synthetic silhouette.
    overlap = (reference != 0) & (candidate != 0)
    if margin:
        padded = np.pad(overlap.astype(np.uint8), 1)
        dist = cv2.distanceTransform(padded, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)[1:-1, 1:-1]
        overlap &= dist > margin
    known = (reference != UNKNOWN) & (candidate != UNKNOWN)
    return overlap, overlap & known


def occupants(image, difference, names):
    values, counts = np.unique(image[difference], return_counts=True)
    return {names[int(value)]: int(count) for value, count in zip(values, counts)}


def check_part(reference, candidate, valid, feature, names, tolerance, minimum):
    code = feature["id"]
    target = reference == code
    actual = candidate == code
    expected = feature.get("reference_visibility", "visible")
    if expected not in ("visible", "absent"):
        raise ValueError("reference_visibility must be visible or absent")
    if expected == "absent" and target.any():
        raise ValueError(f"Reference labels contradict the declared absence of {names[code]}")

    ref_part, model_part = valid & target, valid & actual
    result = {
        "label_id": code, "part": names[code], "reference_visibility": expected,
        "reference_visible_px": int(ref_part.sum()), "model_visible_px": int(model_part.sum()),
        "reference_excluded_px": int((target & ~valid).sum()),
        "model_excluded_px": int((actual & ~valid).sum()),
    }
    empty = np.zeros_like(valid)
    if not valid.any() or (expected == "visible" and not ref_part.any()):
        result.update(status="not_evaluable", reason="No evaluable reference annotation inside common foreground")
        return result, empty, empty, []
    if expected == "absent" and result["model_excluded_px"] and not model_part.any():
        result.update(status="not_evaluable", reason="Model feature is outside the comparable interior")
        return result, empty, empty, []

    # Measure against the full registered feature, including trusted pixels
    # just outside the interior band. Only report source pixels inside it.
    missing, ref_dist = outside_tolerance(ref_part, actual, tolerance)
    extra, model_dist = outside_tolerance(model_part, target, tolerance)
    wholly_missing = ref_part.any() and not actual.any()
    findings = clusters(missing, ref_dist, "reference_only", 1 if wholly_missing else minimum)
    findings += clusters(extra, model_dist, "model_only", 1 if expected == "absent" else minimum)
    findings.sort(key=lambda finding: finding["area_px"], reverse=True)
    result.update(
        status="difference_detected" if findings else "no_difference_above_threshold",
        findings=findings,
        reference_part_replaced_by=occupants(candidate, missing, names),
        model_part_replaces=occupants(reference, extra, names),
    )
    return result, missing, extra, findings


def save_png(path, data):
    if not cv2.imwrite(str(path), data):
        raise OSError(f"Could not write {path}")


def compare_label_view(root, view, labels, margin, tolerance, minimum, output, index):
    reference_path = root / view["reference_labels"]
    model_path = root / view["model_labels"]
    reference, model = read_labels(reference_path, labels), read_labels(model_path, labels)
    if reference.shape != model.shape:
        raise ValueError(f"{view['view']}: label dimensions differ. Register both views first.")
    reference_ids = set(map(int, np.unique(reference))) - {0, UNKNOWN}
    model_ids = set(map(int, np.unique(model))) - {0, UNKNOWN}
    present = reference_ids | model_ids
    names = labels if labels is not None else {code: f"label_{code}" for code in sorted(present)}
    whole_view = "features" not in view
    if whole_view:
        features = [{"id": code, "reference_visibility": "visible" if code in reference_ids else "absent"}
                    for code in sorted(present)]
    else:
        features = view["features"]
    ids = [feature["id"] for feature in features]
    if (not ids and not whole_view
            or any(type(code) is not int or code not in names for code in ids) or len(set(ids)) != len(ids)):
        raise ValueError(f"{view['view']}: use a unique list of declared feature IDs")

    common, known = interior(reference, model, margin)
    checked = known & np.isin(reference, ids) & np.isin(model, ids)
    all_missing, all_extra = np.zeros_like(known), np.zeros_like(known)
    parts = []
    overall = np.full((*known.shape, 3), 243, np.uint8)
    overall[common] = (203, 203, 203)
    overall[known] = (180, 180, 180)
    for feature in features:
        result, missing, extra, findings = check_part(
            reference, model, known, feature, names, tolerance, minimum
        )
        label = feature["id"]
        parts.append(result)
        if result["status"] == "not_evaluable":
            continue
        all_missing |= missing
        all_extra |= extra

        overlay = overall.copy()
        overlay[known & ((reference == label) | (model == label))] = (89, 89, 89)
        overlay[missing] = REFERENCE_COLOR
        overlay[extra] = MODEL_COLOR
        for finding in findings:
            x, y, width, height = finding["bbox_xywh"]
            cv2.rectangle(overlay, (x, y), (x+width-1, y+height-1), (48, 48, 48), 1)
        result["overlay"] = f"{index:02d}-part-{label:03d}.png"
        save_png(output / result["overlay"], overlay)

    overall[all_missing] = REFERENCE_COLOR
    overall[all_extra] = MODEL_COLOR
    overall[all_missing & all_extra] = REPLACEMENT_COLOR
    summary = f"{index:02d}-interior.png"
    save_png(output / summary, overall)
    gaps = int((common & ~known).sum())
    return {
        "overview": summary, "semantic_mode": "all_visible_labels" if whole_view else "selected_features",
        "common_interior_px": int(common.sum()), "compared_px": int(known.sum()),
        "fully_checked_semantic_px": int(checked.sum()),
        "excluded_unknown_px": gaps, "unchecked_label_ids": sorted(present - set(ids)),
        "semantic_requires_review": (whole_view and (not known.any() or gaps > 0)
                                     or any(part["status"] != "no_difference_above_threshold" for part in parts)),
        "reference_labels": file_input(reference_path), "model_labels": file_input(model_path),
        "features": parts,
    }


def run(config_path, output):
    config = json.loads(config_path.read_text(encoding="utf-8"))
    declared = config.get("labels")
    labels = None if declared is None else {int(code): name for code, name in declared.items()}
    views = config["views"]
    names = [view["view"] for view in views]
    if (config["schema_version"] != 1 or not names or len(set(names)) != len(names)
            or any(not name.strip() for name in names)):
        raise ValueError("Use schema version 1 and unique view names")
    if labels is not None and (not labels or len(labels) != len(declared)
            or any(not 1 <= code < UNKNOWN for code in labels)
            or any(not name.strip() for name in labels.values()) or len(set(labels.values())) != len(labels)):
        raise ValueError("Use unique label IDs 1–254 and unique nonempty names")
    coverage = view_coverage(config, names)

    output.mkdir(parents=True, exist_ok=False)
    reports = []
    needs_review = bool(coverage["missing_views"])
    for index, view in enumerate(views, 1):
        margin, tolerance, minimum = (view.get("boundary_margin_px", 3),
                                       view.get("tolerance_px", 3), view.get("min_cluster_area_px", 24))
        if (any(type(n) is not int for n in (margin, tolerance, minimum))
                or margin < 0 or tolerance < 0 or minimum < 1):
            raise ValueError("Expected nonnegative integer margins and positive integer cluster area")

        has_labels = "reference_labels" in view and "model_labels" in view
        has_images = "reference_image" in view and "model_image" in view
        if (("reference_labels" in view) != ("model_labels" in view)
                or ("reference_image" in view) != ("model_image" in view)
                or not (has_labels or has_images) or ("features" in view and not has_labels)):
            raise ValueError(f"{view['view']}: supply a complete label pair or RGB image pair")
        report = {"view": view["view"], "boundary_margin_px": margin, "tolerance_px": tolerance,
                  "min_cluster_area_px": minimum, "features": []}
        if has_labels:
            report.update(compare_label_view(config_path.parent, view, labels, margin, tolerance,
                                              minimum, output, index))
            needs_review |= report["semantic_requires_review"]
        if has_images:
            appearance, overlay = compare_appearance(config_path.parent, view, margin, tolerance,
                                                      minimum, interior, clusters, outside_tolerance)
            if overlay is not None:
                appearance["overlay"] = f"{index:02d}-appearance.png"
                save_png(output / appearance["overlay"], overlay)
            report["appearance"] = appearance
            needs_review |= appearance["status"] != "no_difference_above_threshold" or any(
                appearance[key].get("needs_mask_review", False)
                for key in ("reference_mask", "model_mask")
            )
        reports.append(report)

    report = {"schema_version": 1, "config": file_input(config_path), "requires_review": needs_review,
              "coverage": coverage, "views": reports}
    (output / "interior-differences.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 2 if needs_review else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    args = parser.parse_args()
    try:
        return run(args.config, args.out)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, cv2.error) as error:
        print(f"Interior check could not run: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
