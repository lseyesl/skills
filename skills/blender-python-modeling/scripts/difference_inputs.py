"""Shared registered-view image and foreground inputs for difference checks."""

import cv2
import numpy as np

from analyze_reference_images import foreground_mask
from stage_guard import file_input


def color_image(path):
    data = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if data is None or data.dtype.name != "uint8" or data.ndim != 3 or data.shape[2] not in (3, 4):
        raise ValueError(f"Expected an 8-bit RGB or RGBA image: {path}")
    return data


def binary_mask(path):
    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if image is None or image.dtype.name != "uint8":
        raise ValueError(f"Expected an 8-bit mask: {path}")
    if image.ndim == 3 and image.shape[2] == 4:
        image = image[:, :, 3]
    if image.ndim != 2:
        raise ValueError(f"Expected a grayscale mask or a transparent render: {path}")
    return image > 127


def foreground(root, view, source, image=None):
    mask_key = f"{source}_mask"
    image_key = f"{source}_image"
    if mask_key in view:
        path = root / view[mask_key]
        return binary_mask(path), {"source": "explicit_mask", **file_input(path)}
    label_key = f"{source}_labels"
    if label_key in view:
        path = root / view[label_key]
        data = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if data is None or data.ndim != 2 or data.dtype.name != "uint8":
            raise ValueError(f"Expected an 8-bit single-channel label map: {path}")
        return data != 0, {"source": "label_foreground", **file_input(path)}
    path = root / view[image_key]
    data = color_image(path) if image is None else image
    if data.shape[2] == 4 and data[:, :, 3].min() < 255:
        return data[:, :, 3] > 127, {"source": "alpha", **file_input(path)}
    bgr = data[:, :, :3]
    border = np.concatenate((bgr[0], bgr[-1], bgr[:, 0], bgr[:, -1])).astype(np.float32)
    backdrop = np.median(border, axis=0)
    spread = float(np.percentile(np.linalg.norm(border-backdrop, axis=1), 90))
    if spread <= 12:
        # For a plain background, a low border-derived threshold preserves
        # light materials and narrow gaps that a global split may erase.
        distance = np.linalg.norm(bgr.astype(np.float32)-backdrop, axis=2)
        mask = distance > max(12, spread * 2.5)
        method = "uniform-border-background"
    else:
        mask, method = foreground_mask(bgr, None)
    return mask > 0, {"source": method, "needs_mask_review": True, **file_input(path)}


def view_coverage(config, names):
    required = config.get("required_views", [])
    if (not isinstance(required, list) or not all(isinstance(v, str) and v.strip() for v in required)
            or len(set(required)) != len(required)):
        raise ValueError("required_views must contain unique view names")
    return {"required_views": required, "submitted_views": list(dict.fromkeys(names)),
            "missing_views": [name for name in required if name not in names]}
