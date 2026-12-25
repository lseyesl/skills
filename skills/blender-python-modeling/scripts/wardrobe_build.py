"""Build an editable paper outfit on a native GNM Body snapshot in background Blender."""
import argparse
import json
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from character_asset_output import new_output_path, save_new_blend
from wardrobe import Wardrobe, paper
from wardrobe_garments import dress
from wardrobe_hair import coiffure
from wardrobe_accessories import regalia
from wardrobe_shoes import slippers
from wardrobe_checks import audit


PALETTE = dict(ivory=(.925, .894, .872), silk=(.806, .785, .787), jade=(.403, .564, .493),
               edge=(.65, .75, .62), hair=(.018, .013, .029), lock=(.037, .03, .048),
               gold=(.91, .49, .12), pearl=(1, .93, .81), blue=(.47, .65, .87), sole=(.148, .215, .205))


def build(body, rig, *, garments=None, hair=None, accessories=None, shoes=None, palette=None):
    colors = PALETTE | (palette or {})
    if any(len(rgb) != 3 or not all(0 <= x <= 1 for x in rgb) for rgb in colors.values()):
        raise ValueError("Use linear RGB triples in [0,1]")
    kit = Wardrobe(body, rig, {k: paper(k, v, .58 if k == "gold" else 0) for k, v in colors.items()})
    outfit = dress(kit, **(garments or {}))
    if hair is not False:
        point = coiffure(kit, **(hair or {}))
        if accessories is not False:
            regalia(kit, point, outfit, **(accessories or {}))
    elif accessories is not None and accessories is not False:
        raise ValueError("Hairpin placement requires the coiffure")
    if shoes is not False:
        slippers(kit, **(shoes or {}))
    return kit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    output = new_output_path(args.output)
    report = new_output_path(output.with_suffix(".wardrobe.json"))
    if not bpy.app.background or output.suffix != ".blend":
        raise ValueError("Use background Blender with a new .blend output")
    options = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
    kit = build(bpy.data.objects["Body"], bpy.data.objects["GNM Rig"], **options)
    measures = kit.fit.report()
    save_new_blend(output)
    bpy.ops.wm.open_mainfile(filepath=str(output), use_scripts=False, load_ui=False)
    scene = bpy.context.scene
    results = audit(bpy.data.objects["Body"], bpy.data.collections["Wardrobe"],
                    range(scene.frame_start, scene.frame_end+1))
    with report.open("x", encoding="utf-8") as fp:
        json.dump(dict(measures=measures, options=options, **results), fp, indent=2, allow_nan=False)
    print("Inspect wardrobe contacts:", report, "review_required:", results["review_required"])


if __name__ == "__main__":
    main()
