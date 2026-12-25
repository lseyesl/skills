"""Check no-clobber publication and Asset Browser catalogs using a real Blender save."""

import sys
import tempfile
from pathlib import Path

import bpy

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
from character_asset_output import new_output_path, save_new_blend


def check(directory):
    catalog = directory / "blender_assets.cats.txt"
    catalog.write_text("VERSION 1\n261b6650-a954-42d6-9be7-02727d3eb9ef:Test:Test\n", encoding="utf-8")
    directory = directory.resolve() / "published"
    target_catalog = directory / catalog.name
    output = new_output_path(directory / "character.blend")
    # Two builders both pass the initial existence check before either publishes.
    competing_output = new_output_path(output)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene["build"] = "first"
    save_new_blend(output, catalog=catalog)
    try:
        new_output_path(output)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Accepted an existing output file")
    original = output.read_bytes()
    assert target_catalog.read_bytes() == catalog.read_bytes()

    with target_catalog.open("a", encoding="utf-8") as stream:
        stream.write("\n8f65307d-4ba3-4d13-b250-b4603338736e:Clothing:Clothing\n")
    extended_catalog = target_catalog.read_bytes()
    bpy.context.scene["build"] = "second"
    try:
        save_new_blend(competing_output, catalog=catalog)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Replaced the first builder's output")
    assert output.read_bytes() == original
    assert target_catalog.read_bytes() == extended_catalog
    assert set(directory.iterdir()) == {output, target_catalog}
    bpy.ops.wm.open_mainfile(filepath=str(output))
    assert bpy.context.scene["build"] == "first"

    target_catalog.write_text("VERSION 1\n", encoding="utf-8")
    try:
        save_new_blend(directory / "other.blend", catalog=catalog)
    except ValueError:
        pass
    else:
        raise AssertionError("Published without the body catalog definitions")
    assert target_catalog.read_text() == "VERSION 1\n"
    assert set(directory.iterdir()) == {output, target_catalog}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        check(Path(directory))
    print("CHARACTER_ASSET_OUTPUT_OK")
