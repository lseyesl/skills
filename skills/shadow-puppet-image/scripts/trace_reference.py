"""Make an editable color-tracing draft from the visible pixels of a reference crop."""

import argparse
import hashlib
import json
import re
import tempfile
from pathlib import Path
import xml.etree.ElementTree as ET

import contourpy
import numpy as np
from PIL import Image, ImageDraw, ImageOps

SVG = "http://www.w3.org/2000/svg"
INK = "http://www.inkscape.org/namespaces/inkscape"
ET.register_namespace("", SVG)
ET.register_namespace("inkscape", INK)


def element(parent, tag, **attributes):
    return ET.SubElement(parent, f"{{{SVG}}}{tag}", attributes)


def layer(parent, layer_id, label):
    return element(parent, "g", id=layer_id, **{f"{{{INK}}}groupmode": "layer",
                                               f"{{{INK}}}label": label})


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def path_data(mask):
    """Trace closed 0.5 crossings, retaining all holes and one-pixel features."""
    if not mask.any():
        return ""
    h, w = mask.shape
    if mask.all():
        return f"M0 0H{w}V{h}H0Z"
    grid = np.pad(mask.astype(np.float64), 1)
    contours = contourpy.contour_generator(x=np.arange(w + 2) - .5,
                                            y=np.arange(h + 2) - .5, z=grid)
    commands = []
    for line in contours.lines(.5):
        ring = line[:-1]  # the padded field closes the contour even at a crop edge
        prev = ring - np.roll(ring, 1, axis=0)
        nxt = np.roll(ring, -1, axis=0) - ring
        corners = ring[(prev[:, 0] * nxt[:, 1]) != (prev[:, 1] * nxt[:, 0])]
        if len(corners) >= 3:
            commands.append("M" + " ".join(f"{x:g},{y:g}" for x, y in corners) + "Z")
    return "".join(commands)


def read_region_ids(path, size):
    w, h = size
    owners = Image.new("I", size, 0)
    names = ["unassigned"]
    if not path:
        return np.asarray(owners), ["visible-crop"]
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("regions"), list):
        raise ValueError("regions file needs a regions array")
    if "size" in data and data["size"] != [w, h]:
        raise ValueError("region guide size differs from the selected crop")
    draw = ImageDraw.Draw(owners)
    for entry in data["regions"]:
        if not isinstance(entry, dict):
            raise ValueError("each region needs an id and polygon")
        name, polygon = entry.get("id"), entry.get("polygon")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][\w.-]*", name) or name in names:
            raise ValueError(f"invalid or duplicate region id: {name}")
        if not isinstance(polygon, list) or len(polygon) < 3:
            raise ValueError(f"{name} needs at least three polygon points")
        points = []
        for point in polygon:
            if (not isinstance(point, list) or len(point) != 2 or
                any(type(v) is not int for v in point) or
                not (0 <= point[0] <= w and 0 <= point[1] <= h)):
                raise ValueError(f"{name} has an invalid crop-space point: {point}")
            points.append(tuple(point))
        if len(set(points)) < 3:
            raise ValueError(f"{name} needs at least three distinct points")
        draw.polygon(points, fill=len(names))
        names.append(name)
    return np.asarray(owners), names


def trace(source, crop, mask_path, regions_path, colors):
    with Image.open(source) as image:
        rgba = ImageOps.exif_transpose(image).convert("RGBA")
    width, height = rgba.size
    x, y, w, h = crop or (0, 0, width, height)
    if min(x, y) < 0 or min(w, h) < 1 or x + w > width or y + h > height:
        raise ValueError("crop must be inside the oriented source image")
    if not 2 <= colors <= 32:
        raise ValueError("colors must be between 2 and 32")
    box = (x, y, x + w, y + h)
    pixels = np.asarray(rgba.crop(box))
    alpha = pixels[:, :, 3]
    if mask_path:
        with Image.open(mask_path) as image:
            mask = ImageOps.exif_transpose(image)
            if mask.size != rgba.size or mask.mode not in ("1", "L"):
                raise ValueError("mask must be a grayscale image in oriented source coordinates")
            matte = np.asarray(mask.crop(box).convert("L"))
        alpha = ((alpha.astype(np.uint16) * matte + 127) // 255).astype(np.uint8)

    # Quantize only the pixels present in the visible artwork. Transparent padding
    # often has arbitrary RGB and must not take up a pigment in the palette.
    steps = ((alpha.astype(np.uint16) + 8) // 17).astype(np.uint8)
    visible = steps > 0
    if not visible.any():
        raise ValueError("the selection has no visible pixels after alpha quantization")
    samples = pixels[:, :, :3][visible]
    reduced = Image.fromarray(samples.reshape(1, -1, 3)).quantize(colors=colors)
    labels = np.zeros((h, w), dtype=np.uint8)
    labels[visible] = np.asarray(reduced).ravel()
    palette = np.asarray(reduced.getpalette(), dtype=np.uint8).reshape(-1, 3)
    owners, names = read_region_ids(regions_path, (w, h))
    svg = ET.Element(f"{{{SVG}}}svg", {"width": str(w), "height": str(h), "viewBox": f"0 0 {w} {h}"})
    element(svg, "title").text = f"Visible color trace of {source.name}"
    # Keep an opaque plate opaque at antialiased region seams. A cutout or mask
    # keeps the original alpha, and an isolated region exports without the plate.
    if np.all(steps == 15):
        common = np.bincount(labels.ravel()).argmax()
        element(svg, "rect", id="crop-ground", width=str(w), height=str(h),
                fill="#" + bytes(palette[common]).hex())
    artwork = element(svg, "g", id="artwork")
    has_opacity = np.any((steps > 0) & (steps < 15))
    if has_opacity:
        # Apply opacity once to the assembled artwork to keep overpainted tones
        # from accumulating opacity. Use white masks with explicit opacity.
        defs = element(svg, "defs")
        mask = element(defs, "mask", id="trace-opacity", maskUnits="userSpaceOnUse",
                       x="0", y="0", width=str(w), height=str(h))
        for level in np.unique(steps[visible]):
            element(mask, "path", d=path_data(steps == level), fill="white",
                    opacity=f"{level / 15:.4f}", **{"fill-rule": "evenodd"})
    records = []
    for index, name in enumerate(names):
        owned = (owners == index) & visible
        counts = np.bincount(labels[owned], minlength=len(palette))
        ids = [i for i in counts.argsort()[::-1] if counts[i]]
        records.append({"name": name, "visible_pixels": int(owned.sum()), "paint_paths": len(ids)})
        if not ids:
            continue
        group = layer(artwork, "region-" + name, name)
        if has_opacity:
            group.set("mask", "url(#trace-opacity)")
        # Large base first; smaller dyes cover it. This avoids hairline gaps where
        # adjacent independently antialiased color shapes meet inside one region.
        remaining = owned.copy()
        for i in ids:
            color = "#" + bytes(palette[i]).hex()
            element(group, "path", id=f"paint-{index}-{i}", d=path_data(remaining),
                    fill=color, **{"fill-rule": "evenodd"})
            remaining &= labels != i
    review = {
        "status": "draft_requires_visual_review", "source_file": source.name,
        "source_sha256": digest(source), "source_size": [width, height], "crop_xywh": [x, y, w, h],
        "mask_sha256": digest(mask_path) if mask_path else None,
        "regions_sha256": digest(regions_path) if regions_path else None,
        "colors_requested": colors, "groups": records,
        "background": ("user_mask" if mask_path else "source_alpha" if np.any(alpha < 255)
                       else "opaque_visible_crop_includes_background"),
        "opacity": "rounded to 16 levels (0,17,...,255); contour edges approximated",
        "review": {k: "unreviewed" for k in ("profile_nose_lip_chin", "eye_and_brow",
                                             "two_backdrops_and_cutouts", "visible_layer_boundaries")},
        "hidden_geometry": "unknown",
    }
    return ET.ElementTree(svg), review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="new directory; contains draft.svg and review.json")
    parser.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    parser.add_argument("--mask", type=Path, help="source-size grayscale foreground mask")
    parser.add_argument("--regions", type=Path, help="named ownership polygons in crop coordinates")
    parser.add_argument("--colors", type=int, default=8)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError(f"use a new output directory: {args.output}")
        drawing, review = trace(args.source, args.crop, args.mask, args.regions, args.colors)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
            staged = Path(temp) / "draft"
            staged.mkdir()
            drawing.write(staged / "draft.svg", encoding="utf-8", xml_declaration=True)
            (staged / "review.json").write_text(json.dumps(review, indent=2, ensure_ascii=False) + "\n",
                                               encoding="utf-8")
            staged.rename(args.output)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
