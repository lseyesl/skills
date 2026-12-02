"""Render one editable shot and review the same frames and poses used in its MP4."""
import argparse
import json
import math
from pathlib import Path
import os
import shutil
import sys

from audit_contacts import audit


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def intersects_screen(corners, matrix, width, height):
    """A transformed crop enters the canvas if their projections overlap on all four edge normals."""
    from puppet_core import apply
    a, b, _, c, d, _ = matrix
    quad = [apply(matrix, point) for point in corners]
    for nx, ny in ((1, 0), (0, 1), (-c, a), (-d, b)):
        positions = [nx * x + ny * y for x, y in quad]
        screen_min = min(0, nx * width) + min(0, ny * height)
        screen_max = max(0, nx * width) + max(0, ny * height)
        if max(positions) <= screen_min or min(positions) >= screen_max:
            return False
    return True


def shot_density(rig, poses):
    """Measure maximum stretch of drawn part bounds in the actual output canvas."""
    from puppet_core import draw_parts, logical_size, pose_transforms

    screen_width, screen_height = rig['source_size']
    peaks = {}
    corners = {}
    for part in rig['parts']:
        x, y = part['crop_origin']
        width, height = logical_size(part)
        corners[part['id']] = [(x, y), (x + width, y), (x, y + height), (x + width, y + height)]
    for pose in poses:
        transforms = pose_transforms(rig, pose)
        for part in draw_parts(rig, pose):
            key = part['id']
            matrix = transforms[part['node']]
            if not intersects_screen(corners[key], matrix, screen_width, screen_height):
                continue
            a, b, _, c, d, _ = matrix
            # Largest singular value, also valid for reflection and inherited nonuniform scale.
            stretch = (math.hypot(a + d, c - b) + math.hypot(a - d, c + b)) / 2
            if not math.isfinite(stretch):
                raise ValueError(f'{key}: nonfinite screen transform')
            stretch = round(stretch, 10)  # Ignore floating-point noise at an integer density.
            if key not in peaks or stretch > peaks[key]['peak_scale']:
                peaks[key] = dict(peak_scale=stretch, frame=pose['frame'])
    maximum = max((part['peak_scale'] for part in peaks.values()), default=0)
    return dict(peak_scale=maximum, export_scale=max(1, math.ceil(maximum)), parts=peaks)


def rehearse(shot_file, output, scripts, font_file=None):
    if not (scripts / "toolbox.py").is_file():
        raise ValueError("Install shadow-puppet-part-splitter or specify --splitter-scripts")
    sys.path.insert(0, str(scripts.resolve()))
    import toolbox
    from puppet_core import read_manifest
    from PIL import Image

    shot = read_json(shot_file)
    directory = shot_file.resolve().parent
    manifest = directory / shot["manifest"]
    motion = directory / shot["motion"]
    plan = read_json(motion)
    clips = [clip for clip in plan["clips"] if clip["id"] == shot["clip"]]
    if len(clips) != 1:
        raise ValueError("Choose a unique motion clip")
    frames = [pose["frame"] for pose in clips[0]["frames"]]
    beats = shot["beats"]
    if not beats or not all(isinstance(b, dict) and type(b.get("frame")) is int
                            and min(frames) <= b["frame"] <= max(frames)
                            and isinstance(b.get("label"), str) and b["label"].strip() for b in beats):
        raise ValueError("Each beat needs a frame inside the clip and a display label")
    if [b["frame"] for b in beats] != sorted({b["frame"] for b in beats}):
        raise ValueError("Choose distinct event frames in chronological order")
    contacts = read_json(directory / shot["contacts"]) if "contacts" in shot else None
    if "contacts" in shot and not isinstance(contacts, list):
        raise ValueError("contacts must point to a JSON array")
    caption_font = toolbox.font({"font": font_file})
    rig = read_manifest(manifest)
    sources = shot.get('svg_sources')
    if sources is not None and (not isinstance(sources, str) or not sources.strip()):
        raise ValueError('svg_sources must name a source map')
    density = None
    if sources is not None:
        from export_svg_parts import compatible_scale, export_parts
        _, clips, _ = toolbox.motion_clips(rig, plan, shot['clip'])
        _, keys, pins = clips[0]
        density = shot_density(rig, toolbox.evaluated_poses(rig, keys, pins))
        density['export_scale'] = compatible_scale(manifest, directory / sources, density['export_scale'])
    output.mkdir(parents=True, exist_ok=False)
    if sources is not None:
        try:
            manifest = export_parts(manifest, directory / sources, density['export_scale'], output / 'assets')
        except (OSError, ValueError, RuntimeError):
            if not any(output.iterdir()):
                output.rmdir()
            raise
        rig = read_manifest(manifest)
    config = dict(manifest=str(manifest), motion_plan=str(motion), clip_id=shot["clip"],
                  output=str(output / "preview"), formats=["mp4"])
    if "stage" in shot:
        config["stage"] = str(directory / shot["stage"])
    result = toolbox.animate(config)
    if result["status"] != "ok":
        raise ValueError(f"Shot render failed: {result['issues']}")
    clip = result["clips"][0]
    poses = Path(clip["poses"])
    evaluated = read_json(poses)
    if density is None:
        density = shot_density(rig, evaluated)
    undersampled = []
    for part in rig['parts']:
        row = density['parts'].get(part['id'])
        if row is not None:
            row['raster_scale'] = part.get('raster_scale', 1)
            if row['raster_scale'] < row['peak_scale']:
                undersampled.append(part['id'])
    density['undersampled_parts'] = undersampled
    write(output / 'density.json', density)
    movie = next(Path(path) for path in clip["media"] if Path(path).suffix == ".mp4")
    try:
        os.link(movie, output / "shot.mp4")
    except OSError:
        shutil.copyfile(movie, output / "shot.mp4")
    images = []
    labels = []
    for beat in beats:
        index = beat["frame"] - clip["start_frame"]
        with Image.open(poses.parent / "frames" / f"{index:08d}.png") as image:
            image.thumbnail((320, 180))
            images.append(image.copy())
        labels.append(f"{beat['frame']} | {beat['label']}")
    toolbox.sheet(images, labels, output / "beats.jpg", columns=3, cell_size=(320, 180),
                  caption_font=caption_font)
    status = "not_requested"
    if contacts is not None:
        report = audit(read_json(manifest), evaluated, contacts, scripts)
        write(output / "contacts.json", report)
        status = report["status"]
    write(output / "review.json", dict(clip=shot["clip"], fps=result["fps"],
          frames=clip["frame_count"], start_frame=clip["start_frame"], beats=beats,
          video="shot.mp4", board="beats.jpg", density="density.json", contact_status=status,
          visual_review="pending", audio="silent"))
    return status


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="new take directory")
    parser.add_argument("--font", help="caption font supporting the event labels")
    parser.add_argument("--splitter-scripts", type=Path, default=Path(__file__).resolve().parents[2]
                        / "shadow-puppet-part-splitter/scripts")
    args = parser.parse_args()
    try:
        status = rehearse(args.shot, args.output.resolve(), args.splitter_scripts, args.font)
    except (OSError, ImportError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        parser.exit(2, f"{exc}\n")
    print(args.output / "review.json")
    sys.exit(1 if status == "fail" else 0)
