"""Locate contiguous differences in registered visible-part masks and feature lines."""

import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np

from analyze_reference_images import iou
from stage_guard import file_input
from difference_inputs import binary_mask as read_mask, foreground, view_coverage


def outside_tolerance(source, target, tolerance):
    # Distance to the entire other region, so near-aligned raster edges are ignored.
    if not target.any():
        return source.copy(), None
    distance = cv2.distanceTransform((~target).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    return source & (distance > tolerance), distance


def clusters(difference, distances, kind, minimum):
    count, labels, stats, _ = cv2.connectedComponentsWithStats(difference.astype(np.uint8), connectivity=8)
    findings = []
    for label, (x, y, width, height, area) in enumerate(stats[1:count], 1):
        if area < minimum:
            continue
        region = labels[y:y + height, x:x + width] == label
        maximum = None if distances is None else round(
            float(distances[y:y + height, x:x + width][region].max()), 2
        )
        findings.append({
            "kind": kind,
            "bbox_xywh": [int(x), int(y), int(width), int(height)],
            "area_px": int(area),
            "max_distance_px": maximum,
        })
    return findings


def compare(reference, candidate, tolerance, minimum):
    ref_only, ref_distance = outside_tolerance(reference, candidate, tolerance)
    model_only, model_distance = outside_tolerance(candidate, reference, tolerance)
    # An entirely absent feature is a finding even for a very small mask.
    missing = not candidate.any()
    findings = clusters(ref_only, ref_distance, "reference_only", 1 if missing else minimum)
    findings += clusters(model_only, model_distance, "model_only", minimum)
    findings.sort(key=lambda finding: finding["area_px"], reverse=True)

    overlay = np.full((*reference.shape, 3), 242, np.uint8)
    overlay[reference | candidate] = (190, 190, 190)
    overlay[reference & candidate] = (91, 91, 91)
    overlay[ref_only] = (210, 113, 17)  # BGR blue: reference only
    overlay[model_only] = (52, 63, 222)  # BGR red: model only
    for finding in findings:
        x, y, width, height = finding["bbox_xywh"]
        cv2.rectangle(overlay, (x, y), (x + width - 1, y + height - 1), (48, 48, 48), 1)

    return {
        "status": "difference_detected" if findings else "no_difference_above_threshold",
        "iou": round(iou(reference, candidate), 5),
        "candidate_feature_missing": missing,
        "findings": findings,
    }, overlay


def run(config_path, output):
    config = json.loads(config_path.read_text(encoding="utf-8"))
    checks = list(config.get("checks", []))
    for view in config.get("views", []):
        checks.append(dict(view, part="whole_view", feature="foreground_silhouette"))
    coverage = view_coverage(config, [check["view"] for check in checks])
    identities = [(check["part"], check["view"], check["feature"]) for check in checks]
    if (config["schema_version"] != 1 or not identities or len(set(identities)) != len(identities)
            or any(not field.strip() for identity in identities for field in identity)):
        raise ValueError("Use schema version 1 and unique, nonempty part/view/feature combinations")

    output.mkdir(parents=True, exist_ok=False)
    results = []
    for index, check in enumerate(checks, start=1):
        result = {field: check[field] for field in ("part", "view", "feature")}
        results.append(result)
        if check.get("not_evaluable"):
            result.update(status="not_evaluable", reason=check["not_evaluable"])
            continue
        tolerance, minimum = check["tolerance_px"], check["min_cluster_area_px"]
        if type(tolerance) is not int or tolerance < 0 or type(minimum) is not int or minimum < 1:
            raise ValueError("Expected a nonnegative integer tolerance and positive integer cluster area")
        reference, ref_input = foreground(config_path.parent, check, "reference")
        candidate, model_input = foreground(config_path.parent, check, "model")
        result.update(tolerance_px=tolerance, min_cluster_area_px=minimum,
                      reference_mask=ref_input, model_mask=model_input)
        if reference.shape != candidate.shape:
            raise ValueError(f"Mask dimensions differ for {result['feature']}. Register the full view first.")
        if not reference.any():
            result.update(status="not_evaluable", reason="Empty reference mask")
            continue
        metrics, overlay = compare(reference, candidate, tolerance, minimum)
        image = output / f"{index:02d}-overlay.png"
        if not cv2.imwrite(str(image), overlay):
            raise OSError(f"Could not write {image}")
        result.update(metrics, overlay=image.name)

    needs_review = any(result["status"] != "no_difference_above_threshold" for result in results)
    needs_review |= bool(coverage["missing_views"]) or any(
        item.get(key, {}).get("needs_mask_review", False)
        for item in results for key in ("reference_mask", "model_mask")
    )
    report = {"schema_version": 1, "config": file_input(config_path), "requires_review": needs_review,
              "coverage": coverage, "checks": results}
    (output / "regional-differences.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return 2 if needs_review else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    args = parser.parse_args()
    try:
        return run(args.config, args.out)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, cv2.error) as error:
        print(f"Regional check could not run: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
