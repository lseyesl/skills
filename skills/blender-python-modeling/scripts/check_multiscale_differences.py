"""Run registered regional/interior comparisons at native and enlarged scales."""

import argparse
import copy
import json
import math
from pathlib import Path

from stage_guard import file_input


INPUTS = {
    "reference_image", "model_image", "reference_mask", "model_mask",
    "reference_labels", "model_labels",
}


def scaled_pixels(value, scale, power=1):
    if type(value) is not int:
        raise ValueError("Pixel and area thresholds must be integers")
    return math.ceil(value * scale**power)


def resize_input(source, target, scale, categorical):
    import cv2

    pixels = cv2.imread(str(source), cv2.IMREAD_UNCHANGED)
    if pixels is None:
        raise ValueError(f"Cannot read registered input: {source}")
    height, width = pixels.shape[:2]
    resolution = max(1, round(width * scale)), max(1, round(height * scale))
    if categorical:
        resized = cv2.resize(pixels, resolution, interpolation=cv2.INTER_NEAREST_EXACT)
    else:
        method = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
        if pixels.ndim == 3 and pixels.shape[2] == 4:
            # Prevent RGB outside the cutout from tinting its sampled boundary.
            alpha = pixels[:, :, 3].astype("float32") / 255
            premultiplied = pixels[:, :, :3].astype("float32") * alpha[:, :, None]
            color = cv2.resize(premultiplied, resolution, interpolation=method)
            alpha = cv2.resize(alpha, resolution, interpolation=method).clip(0, 1)
            color = color / alpha[:, :, None].clip(.0001)
            channels = cv2.split(color.clip(0, 255).round().astype("uint8"))
            resized = cv2.merge((*channels, (alpha * 255).round().astype("uint8")))
        else:
            resized = cv2.resize(pixels, resolution, interpolation=method)
    if not cv2.imwrite(str(target), resized):
        raise OSError(f"Unable to save {target}")


def prepare(config_path, folder, scale, mode):
    config = copy.deepcopy(json.loads(config_path.read_text(encoding="utf-8")))
    folder.mkdir(parents=True, exist_ok=False)
    files = {}
    for item in config.get("checks", []) + config.get("views", []):
        if item.get("not_evaluable"):
            continue
        if mode == "interior":
            item.setdefault("tolerance_px", 3)
            item.setdefault("min_cluster_area_px", 24)
            item.setdefault("boundary_margin_px", 3)
        for field in ("tolerance_px", "boundary_margin_px", "min_cluster_area_px"):
            if field in item:
                item[field] = scaled_pixels(item[field], scale, 2 if field == "min_cluster_area_px" else 1)
        for field in sorted(INPUTS & item.keys()):
            source = (config_path.parent / item[field]).resolve()
            if scale == 1:
                item[field] = str(source)
                continue
            categorical = not field.endswith("_image")
            cache_key = source, categorical
            if cache_key not in files:
                target = folder / f"input-{len(files) + 1:03d}.png"
                resize_input(source, target, scale, categorical)
                files[cache_key] = target.name
            item[field] = files[cache_key]
    prepared = folder / "config.json"
    prepared.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return prepared


def statuses(mode, report):
    if mode == "regional":
        return {tuple(item[key] for key in ("view", "part", "feature")): item["status"]
                for item in report["checks"]}
    result = {}
    for item in report["views"]:
        if "appearance" in item:
            result[(item["view"], "appearance")] = item["appearance"]["status"]
        for part in item["features"]:
            result[(item["view"], "label", part["label_id"])] = part["status"]
    return result


def validate_scales(scales, diagnostic_only=False):
    if (len(scales) < 2 or len(set(scales)) != len(scales)
            or any(not math.isfinite(scale) or scale <= 0 for scale in scales)):
        raise ValueError("Supply at least two distinct positive finite scales")
    if not diagnostic_only and (1 not in scales or max(scales) <= 1):
        raise ValueError("Review requires native scale 1 and an enlarged scale > 1")


def run(config, output, mode, scales, *, diagnostic_only=False):
    validate_scales(scales, diagnostic_only)
    import check_interior_differences
    import check_regional_differences

    output.mkdir(parents=True, exist_ok=False)
    checker = {"regional": check_regional_differences, "interior": check_interior_differences}[mode]
    checks = {}
    runs = []
    for index, scale in enumerate(scales, 1):
        folder = output / f"scale-{index:02d}"
        prepared = prepare(config, folder, scale, mode)
        result = folder / "results"
        checker.run(prepared, result)
        report_file = result / f"{mode}-differences.json"
        report = json.loads(report_file.read_text(encoding="utf-8"))
        runs.append({"scale": scale, "report": str(report_file.relative_to(output)),
                     "requires_review": report["requires_review"]})
        for identity, status in statuses(mode, report).items():
            checks.setdefault(identity, []).append({"scale": scale, "status": status})
    requires_review = diagnostic_only or any(item["requires_review"] for item in runs)
    summary = {"schema_version": 1, "config": file_input(config), "mode": mode,
               "diagnostic_only": diagnostic_only, "requires_review": requires_review, "runs": runs, "checks": []}
    for identity, outcomes in checks.items():
        scale_sensitive = len({item["status"] for item in outcomes}) > 1 or len(outcomes) != len(runs)
        summary["checks"].append({"identity": identity, "results": outcomes, "scale_sensitive": scale_sensitive})
    (output / "multiscale-differences.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 2 if requires_review else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=["regional", "interior"], required=True)
    parser.add_argument("--scales", nargs="+", type=float, default=[1., 2.])
    parser.add_argument("--diagnostic-only", action="store_true",
                        help="Allow arbitrary scale pairs. Always request review (exit 2).")
    args = parser.parse_args()
    try:
        validate_scales(args.scales, args.diagnostic_only)
    except ValueError as exc:
        parser.error(str(exc))
    raise SystemExit(run(args.config.resolve(), args.out.resolve(), args.mode, args.scales,
                         diagnostic_only=args.diagnostic_only))


if __name__ == "__main__":
    main()
