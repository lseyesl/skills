"""Publish complete character assets without replacing another build or user file."""

import os
import shutil
import tempfile
from pathlib import Path

import bpy


def new_output_path(path):
    # Resolve only the parent: a dangling symlink also occupies the output name.
    output = path.parent.resolve() / path.name
    if os.path.lexists(output):
        raise FileExistsError(f"Choose a new output file: {output}")
    return output


def publish_new(staged, destination):
    # Both files are on the same filesystem. Windows rename also refuses replacement.
    if os.name == "nt":
        os.rename(staged, destination)
    else:
        os.link(staged, destination)


def catalog_rows(path):
    return [line for raw in path.read_text(encoding="utf-8-sig").splitlines()
            if (line := raw.strip()) and not line.startswith("#")]


def save_new_blend(output, *, catalog=None):
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        stage = Path(directory)
        blend = stage / "asset.blend"
        result = bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True, copy=True)
        if "FINISHED" not in result:
            raise RuntimeError(f"Blender did not finish saving {output}")

        if catalog is not None:
            destination = output.with_name(catalog.name)
            if destination == output:
                raise ValueError(f"Choose a different name from the asset catalog: {output}")
            staged_catalog = stage / catalog.name
            shutil.copyfile(catalog, staged_catalog)
            try:
                publish_new(staged_catalog, destination)
            except FileExistsError:
                # A pre-existing catalog may include other assets. Preserve it verbatim.
                existing = catalog_rows(destination)
                required = catalog_rows(staged_catalog)
                if existing[:1] != required[:1] or not set(required[1:]).issubset(existing[1:]):
                    raise ValueError(f"Catalog lacks required definitions; choose a new directory: {destination}")
        publish_new(blend, output)
