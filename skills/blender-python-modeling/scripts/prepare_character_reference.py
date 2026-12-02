"""Prepare one pinned Blender reference archive in a new task directory."""

import argparse
import hashlib
import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen


# Each archive is verified before any of its members are extracted.
PACKAGES = {
    "human": (
        "human-base-meshes-bundle-v1.4.1.zip",
        "811f43accbb31a88266d932f8f5563b2d13586fca0ba2693aad1f5fe582b3515",
        "human-base-meshes-bundle-v1.4.1/human_base_meshes_bundle.blend",
    ),
    "snow": (
        "Snow_v4.2.zip",
        "98d58ef3a07083ede14140bc462cccb55d317062846aa0eb652d2e4a7ac422a6",
        "Snow/snow_v4.2.blend",
    ),
    "rain": (
        "Rain v3.3.zip",
        "80217f163f6392dc829233d63c2cfb5e1376775bc34101ad14f39631fea70d24",
        "Rain v3.3/rain_v3.2.blend",
    ),
    "ellie": (
        "ellie-pose-library-v2.0.0.zip",
        "547a997488b91683df68eb2925423fcfbbb1b6e3e7bedd0d4cd4f67d23090231",
        "asset-demo-bundle-4.0-ellie-animation/ellie_animation/ellie_animation.blend",
    ),
}
BUCKET = "https://huggingface.co/buckets/lseyesl/mv_assets/resolve/blender_models/"


def prepare(model, output, archive=None):
    filename, expected, entry = PACKAGES[model]
    output = output.absolute()
    if os.path.lexists(output):
        raise FileExistsError(f"Choose a new directory or use the prepared file at {output / entry}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        staging = Path(staging)
        if archive is None:
            request = Request(BUCKET + quote(filename))
            if token := os.environ.get("HF_TOKEN"):
                request.add_unredirected_header("Authorization", f"Bearer {token}")
            archive = staging / filename
            with urlopen(request, timeout=60) as response, archive.open("wb") as target:
                shutil.copyfileobj(response, target)
        with archive.open("rb") as stream:
            digest = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
            if digest.hexdigest() != expected:
                raise ValueError(f"{filename}: SHA-256 mismatch (expected {expected})")
            stream.seek(0)
            with zipfile.ZipFile(stream) as package:
                package.getinfo(entry)
                folder = staging / "extracted"
                package.extractall(folder)
        folder.rename(output)
    return output / entry


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=PACKAGES)
    parser.add_argument("output", type=Path, help="new directory for this reference")
    parser.add_argument("--archive", type=Path, help="use a local ZIP instead of the HF bucket")
    args = parser.parse_args()
    try:
        print(prepare(args.model, args.output, args.archive))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"{exc}\n")
