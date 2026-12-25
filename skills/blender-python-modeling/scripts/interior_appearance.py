"""Image-only evidence for visible surfaces whose features have no labels."""

import math

import cv2
import numpy as np

from difference_inputs import color_image, foreground
from stage_guard import file_input


def compare_appearance(root, view, margin, tolerance, minimum, interior, clusters, outside_tolerance):
    reference_path = root / view["reference_image"]
    model_path = root / view["model_image"]
    reference, model = color_image(reference_path), color_image(model_path)
    settings = view.get("appearance", {})
    delta_e = settings.get("delta_e", 18.0)
    edge_low = settings.get("edge_low", 35)
    edge_high = settings.get("edge_high", 90)
    if (type(delta_e) not in (int, float) or not math.isfinite(delta_e) or delta_e <= 0
            or type(edge_low) is not int or type(edge_high) is not int
            or not 0 < edge_low < edge_high <= 255):
        raise ValueError("Use delta_e > 0 and integer edge thresholds 0 < low < high <= 255")
    ref_fg, ref_source = foreground(root, view, "reference", reference)
    model_fg, model_source = foreground(root, view, "model", model)
    if reference.shape[:2] != model.shape[:2] or ref_fg.shape != reference.shape[:2] or model_fg.shape != model.shape[:2]:
        raise ValueError("Registered RGB images and foreground masks must share canvas dimensions")
    valid, _ = interior(ref_fg, model_fg, margin)
    result = {
        "reference_image": file_input(reference_path), "model_image": file_input(model_path),
        "reference_mask": ref_source, "model_mask": model_source, "compared_px": int(valid.sum()),
        "reference_foreground_px": int(ref_fg.sum()), "model_foreground_px": int(model_fg.sum()),
        "excluded_foreground_px": int(((ref_fg | model_fg) & ~valid).sum()),
        "delta_e_threshold": delta_e, "edge_low": edge_low, "edge_high": edge_high,
    }
    if not valid.any():
        result.update(status="not_evaluable", reason="No common interior after applying the boundary margin")
        return result, None

    foreground_rgb = []
    edges = []
    for image in (reference, model):
        bgr = cv2.GaussianBlur(image[:, :, :3], (3, 3), 0)
        foreground_rgb.append(cv2.cvtColor(bgr.astype(np.float32) / 255, cv2.COLOR_BGR2LAB))
        lightness = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        edges.append((cv2.Canny(lightness, edge_low, edge_high) != 0) & valid)

    distance = np.linalg.norm(foreground_rgb[0] - foreground_rgb[1], axis=2)
    color_change = (distance > delta_e) & valid
    missing, ref_dist = outside_tolerance(edges[0], edges[1], tolerance)
    extra, model_dist = outside_tolerance(edges[1], edges[0], tolerance)
    findings = clusters(color_change, distance, "color_or_tone", minimum)
    for finding in findings:
        finding["max_delta_e"] = finding.pop("max_distance_px")
    # Thin features need a length-like pixel cutoff rather than a filled area.
    edge_minimum = max(3, math.ceil(math.sqrt(minimum)))
    findings += clusters(missing, ref_dist, "reference_edge_only", edge_minimum)
    findings += clusters(extra, model_dist, "model_edge_only", edge_minimum)
    findings.sort(key=lambda item: item["area_px"], reverse=True)

    overlay = np.full((*valid.shape, 3), 243, np.uint8)
    overlay[valid] = (182, 182, 182)
    overlay[color_change] = (28, 160, 226)
    overlay[missing] = (210, 113, 17)
    overlay[extra] = (52, 63, 222)
    for finding in findings:
        x, y, w, h = finding["bbox_xywh"]
        cv2.rectangle(overlay, (x, y), (x+w-1, y+h-1), (48, 48, 48), 1)
    result.update(status="difference_detected" if findings else "no_difference_above_threshold",
                  min_edge_pixels=edge_minimum, findings=findings)
    return result, overlay
