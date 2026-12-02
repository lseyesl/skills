"""Check SVG drawing structure and render a crop-size contact sheet against two mattes."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image, ImageOps


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def inspect_drawing(source, expected):
    root = ET.parse(source).getroot()
    if local_name(root.tag) != "svg":
        raise ValueError("expected an SVG drawing")
    box = [float(v) for v in re.split(r"[,\s]+", root.get("viewBox", "").strip())]
    if len(box) != 4 or not all(map(math.isfinite, box)) or min(box[2:]) <= 0:
        raise ValueError("expected a finite viewBox with positive width and height")
    paths = []
    groups = {}
    ids = set()
    shapes = {"path", "polygon", "polyline", "rect", "circle", "ellipse", "line", "use"}
    for node in root.iter():
        tag = local_name(node.tag)
        if tag in {"image", "feImage", "foreignObject"}:
            raise ValueError(f"replace the embedded or linked {tag} with editable vector artwork")
        for key, value in node.attrib.items():
            if local_name(key) == "href" and not value.startswith("#"):
                raise ValueError("drawing uses an external resource")
        node_id = node.get("id")
        if node_id and node_id in ids:
            raise ValueError(f"duplicate SVG id: {node_id}")
        if node_id:
            ids.add(node_id)
        if tag == "g" and node_id and any(local_name(n.tag) in shapes for n in node.iter()):
            groups[node_id] = sum(local_name(n.tag) == "path" for n in node.iter())
        if tag == "path" and node.get("d", "").strip():
            paths.append(node)
    if not groups or not paths:
        raise ValueError("expected editable paths in named drawing groups")
    for group_id in expected:
        if group_id not in groups:
            raise ValueError(f"expected a non-empty group named {group_id!r}")
    return {"viewBox": box, "path_count": len(paths), "named_groups": groups}


def review(svg, reference, crop, expected, inkscape, out):
    report = inspect_drawing(svg, expected)
    with Image.open(reference) as image:
        original = ImageOps.exif_transpose(image).convert("RGBA")
    x, y, w, h = crop or (0, 0, *original.size)
    if min(x, y) < 0 or min(w, h) <= 0 or x+w > original.width or y+h > original.height:
        raise ValueError("reference crop must fit the oriented input")
    original = original.crop((x, y, x+w, y+h))
    _, _, vw, vh = report["viewBox"]
    if not math.isclose(vw / vh, w / h, rel_tol=1e-5):
        raise ValueError("source crop and SVG viewBox must have matching proportions")
    def rasterize(filename, group_id=None):
        command = [inkscape, str(svg.resolve()), "--export-area-page", f"--export-width={w}",
                   f"--export-height={h}", "--export-background-opacity=0"]
        if group_id is not None:
            command.extend([f"--export-id={group_id}", "--export-id-only"])
        command.append(f"--export-filename={(out / filename).resolve()}")
        subprocess.run(command, check=True)
        with Image.open(out / filename) as image:
            result = image.convert("RGBA")
        if result.size != (w, h) or result.getchannel("A").getbbox() is None:
            raise ValueError(f"empty or wrong-size render: {filename}")
        return result

    drawn = rasterize("vector.png")
    isolated = []
    for index, group_id in enumerate(expected, 1):
        filename = f"group-{index}.png"
        alpha = rasterize(filename, group_id).getchannel("A")
        isolated.append({"id": group_id, "file": filename, "visible_bbox": alpha.getbbox(),
                         "alpha_range": alpha.getextrema()})
    sheet = Image.new("RGB", (w * 3, h))
    for index, (sprite, color) in enumerate(((original, "#e9d6aa"), (drawn, "#e9d6aa"),
                                             (drawn, "#496d7b"))):
        matte = Image.new("RGBA", sprite.size, color)
        matte.alpha_composite(sprite)
        sheet.paste(matte.convert("RGB"), (index * w, 0))
    sheet.save(out / "review.png")
    report.update(svg_sha256=hashlib.sha256(svg.read_bytes()).hexdigest(),
                  reference_sha256=hashlib.sha256(reference.read_bytes()).hexdigest(),
                  crop_xywh=[x,y,w,h], raster_alpha_range=drawn.getchannel("A").getextrema(),
                  panels=["reference", "SVG on warm matte", "SVG on cool matte"],
                  isolated_groups=isolated, visual_review="pending", hidden_geometry="unknown")
    (out / "review.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                    encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path, help="new directory for review.png and vector.png")
    parser.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    parser.add_argument("--group", action="append", default=[], help="required SVG group ID; repeatable")
    parser.add_argument("--inkscape", default="inkscape", help="path to Inkscape 1.x")
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError(f"use a new output directory: {args.output}")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
            stage = Path(temp) / "review"
            stage.mkdir()
            review(args.svg, args.reference, args.crop, args.group, args.inkscape, stage)
            stage.rename(args.output)
    except (ValueError, OSError, ET.ParseError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
