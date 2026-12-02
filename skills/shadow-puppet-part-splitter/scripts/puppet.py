#!/usr/bin/env python3
"""Validate exported 2D parts and render reference/relative joint poses.

Does not segment images, infer anatomy, or certify visual quality.
"""
import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageChops


from puppet_core import (require, number, pair, asset, index, read_manifest,
                         IDENTITY, multiply, inverse, pose_transforms, transforms, draw_parts, logical_size, apply)


def visible_diff(a, b):
    # Ignore RGB under zero alpha, but compare both alpha and premultiplied RGB.
    channels=[]
    for im in (a,b):
        alpha=im.getchannel("A")
        channels.append(Image.merge("RGBA", tuple(ImageChops.multiply(im.getchannel(c), alpha) for c in "RGB")+(alpha,)))
    d=ImageChops.difference(*channels)
    changed=Image.new("L", a.size)
    for channel in d.split():
        changed=ImageChops.lighter(changed, channel)
    return changed


def load_manifest(path, allow_unverified=False, textures=None):
    path = Path(path).resolve()
    data = read_manifest(path, allow_unverified=allow_unverified)
    for part in data['parts']:
        key = part['id']
        with Image.open(asset(path.parent, part['file'])) as im:
            require(list(im.size) == part['pixel_size'], f'{key}: pixel_size mismatch')
            rgba = im.convert('RGBA')
            if textures is not None:
                textures[key] = rgba
            alpha = rgba.getchannel('A')
            require(alpha.getextrema()[1] > 0, f'{key}: part empty')
            mask_name = part.get('inferred_region_mask')
            if mask_name:
                with Image.open(asset(path.parent, mask_name)) as mask:
                    require(mask.mode == 'L' and mask.size == im.size, f'{key}: expected same-size L mask')
                    require(mask.getextrema()[1] > 0, f'{key}: empty inferred mask')
                    require(all(not m or a for m, a in zip(mask.tobytes(), alpha.tobytes())),
                            f'{key}: inferred mask marks transparent pixels')
    return data


def render(path, angles=None, pose=None, enforce_limits=True, diagnostic=False):
    _, renderer = prepare_renderer(path, diagnostic)
    return renderer(pose if pose is not None else {'angles': {} if angles is None else angles}, enforce_limits)


def transform_part(image, part, matrix, canvas_size, resample=Image.Resampling.BILINEAR):
    """Sample a native RGBA texture or L mask onto the logical canvas."""
    scale = part.get('raster_scale', 1)
    ox, oy = part['crop_origin']
    a, b, c, d, e, f = inverse(matrix)
    if scale == 1 and matrix != IDENTITY:
        return image.transform(canvas_size, Image.Transform.AFFINE,
                               (a, b, c - ox, d, e, f - oy), resample)
    canvas = Image.new(image.mode, canvas_size)
    if matrix == IDENTITY and image.width % scale == 0 and image.height % scale == 0:
        rest = image if scale == 1 else image.resize((image.width // scale, image.height // scale), Image.Resampling.BOX)
        canvas.paste(rest, (ox, oy))
        return canvas

    # Only evaluate the onscreen footprint. The transform maps samples directly
    # into the original texture; thin cutwork retains subpixel coverage in motion.
    logical_w, logical_h = logical_size(part)
    right, bottom = ox + logical_w, oy + logical_h
    corners = [apply(matrix, xy) for xy in ((ox, oy), (right, oy), (ox, bottom), (right, bottom))]
    left = max(0, math.floor(min(x for x, _ in corners)))
    top = max(0, math.floor(min(y for _, y in corners)))
    width = min(canvas.width, math.ceil(max(x for x, _ in corners))) - left
    height = min(canvas.height, math.ceil(max(y for _, y in corners))) - top
    if width <= 0 or height <= 0:
        return canvas
    footprint = scale * max(math.hypot(a, d), math.hypot(b, e))
    samples = max(1, min(4, math.ceil(footprint - 1e-8)))
    unit = scale / samples
    mapping = (a * unit, b * unit, scale * (a * left + b * top + c - ox),
               d * unit, e * unit, scale * (d * left + e * top + f - oy))
    layer = image.transform((width * samples, height * samples), Image.Transform.AFFINE,
                            mapping, resample)
    if samples > 1:
        layer = layer.resize((width, height), Image.Resampling.BOX)
    canvas.paste(layer, (left, top))
    return canvas


def prepare_renderer(path, diagnostic=False):
    textures = {}
    data = load_manifest(path, allow_unverified=diagnostic, textures=textures)
    default_layers = draw_parts(data, {})
    rest_crops = {}

    def draw(pose, enforce_limits=True):
        matrices = pose_transforms(data, pose, enforce_limits)
        canvas = Image.new('RGBA', tuple(data['source_size']))
        layers = draw_parts(data, pose) if pose and 'draw_order' in pose else default_layers
        for part in layers:
            im = textures[part['id']]
            ox, oy = part['crop_origin']
            matrix = matrices[part['node']]
            scale = part.get('raster_scale', 1)
            if matrix == IDENTITY and im.width % scale == 0 and im.height % scale == 0:
                if scale > 1:
                    key = part['id']
                    if key not in rest_crops:
                        rest_crops[key] = im.resize((im.width // scale, im.height // scale), Image.Resampling.BOX)
                    im = rest_crops[key]
                canvas.alpha_composite(im, (ox, oy))
            else:
                canvas.alpha_composite(transform_part(im, part, matrix, canvas.size))
        return canvas

    return data, draw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "render"))
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--angles", default="{}", help="JSON node-to-relative-angle mapping")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "check":
            data = load_manifest(args.manifest)
            print(json.dumps({"status": "valid", "nodes": len(data["nodes"]),
                              "parts": len(data["parts"]), "visual_qa": "not_checked"}))
        else:
            require(args.output is not None, "render requires --output")
            data = load_manifest(args.manifest)
            root = args.manifest.resolve().parent
            protected = {args.manifest.resolve()}
            for part in data["parts"]:
                protected.add(asset(root, part["file"]))
                if part.get("inferred_region_mask"):
                    protected.add(asset(root, part["inferred_region_mask"]))
            # Keep previews from overwriting source parts, masks or the manifest.
            require(not args.output.resolve().is_relative_to(args.manifest.resolve().parent / "parts")
                    and not args.output.resolve().is_relative_to(args.manifest.resolve().parent / "masks")
                    and args.output.resolve() not in protected, "output would overwrite asset data")
            require(args.output.suffix.lower() == ".png", "output must be PNG")
            image = render(args.manifest, json.loads(args.angles))
            args.output.parent.mkdir(parents=True, exist_ok=True)
            image.save(args.output)
            print(f"Rendered {args.output}; visual QA remains required")
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
