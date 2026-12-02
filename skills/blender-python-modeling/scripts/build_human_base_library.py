"""Build the four editable body collections from the official Human Base Meshes bundle."""

import argparse
import hashlib
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from character_asset_output import new_output_path, save_new_blend


COLLECTIONS = [f"Body {body} - {style}" for body in ("Female", "Male")
               for style in ("Realistic", "Stylized")]


def build(source, output):
    output = new_output_path(output)
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    if source_hash != "3c121505651140ceb4d69fd1d8923f7788ffadd81672f5be14845a5f2c75c137":
        raise ValueError("Expected the Human Base Meshes v1.4.1 source blend")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(str(source), link=False) as (library, target):
        missing = set(COLLECTIONS) - set(library.collections)
        if missing:
            raise ValueError(f"Missing body collections: {sorted(missing)}")
        target.collections = COLLECTIONS.copy()
    for collection in target.collections:
        bpy.context.scene.collection.children.link(collection)
        collection["source"] = "Human Base Meshes v1.4.1 | Blender Studio & Blender community"
        collection["source_sha256"] = source_hash
        collection["license"] = "CC0-1.0"
        for obj in collection.all_objects:
            # The original bundle has copied driver channels for two absent masks.
            if obj.animation_data:
                for curve in list(obj.animation_data.drivers):
                    if curve.data_path in ('modifiers["mask_arms"].show_viewport',
                                           'modifiers["mask_legs"].show_viewport'):
                        modifier = curve.data_path.split('"')[1]
                        if modifier not in obj.modifiers:
                            obj.animation_data.drivers.remove(curve)
            # Store editable base topology. The full sculpt levels live in the original.
            for modifier in list(obj.modifiers):
                if modifier.type == "MULTIRES":
                    obj.modifiers.remove(modifier)
    bpy.data.orphans_purge(do_recursive=True)
    catalog = Path(__file__).resolve().parents[1] / "assets/characters/blender_assets.cats.txt"
    save_new_blend(output, catalog=catalog)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    build(args.source.resolve(), args.output)
