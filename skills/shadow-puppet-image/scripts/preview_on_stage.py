"""Place a transparent puppet at its planned screen height on a supplied stage."""

import argparse
from pathlib import Path

from PIL import Image, ImageOps


def compose(character, background, height, anchor):
    if height < 1:
        raise ValueError("height must be positive")
    puppet = character.convert("RGBA")
    alpha = puppet.getchannel("A")
    if alpha.getextrema()[0] >= 16:
        raise ValueError("use a character cutout with a transparent background")
    # Ignore near-invisible matte noise for positioning, retain the alpha in the artwork.
    bounds = alpha.point(lambda v: 255 if v >= 16 else 0).getbbox()
    if bounds is None:
        raise ValueError("the character has no visible pixels")
    puppet = puppet.crop(bounds)
    width = max(1, round(height * puppet.width / puppet.height))
    left, top = anchor[0] - width // 2, anchor[1] - height
    stage = background.convert("RGBA")
    if left >= stage.width or left + width <= 0 or top >= stage.height or top + height <= 0:
        raise ValueError("the character is outside the stage")
    stage.alpha_composite(puppet.resize((width, height), Image.Resampling.LANCZOS), (left, top))
    return stage, (left, top, left + width, top + height)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("character", type=Path)
    parser.add_argument("background", type=Path)
    parser.add_argument("output", type=Path, help="new PNG file")
    parser.add_argument("--height", type=int, required=True, help="character height in shot pixels")
    parser.add_argument("--anchor", type=int, nargs=2, required=True, metavar=("X", "Y"),
                        help="center of the character's bottom edge, measured from top left")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".png":
        parser.error("use a .png output path")
    try:
        with Image.open(args.character) as character, Image.open(args.background) as background:
            shot, bounds = compose(ImageOps.exif_transpose(character), ImageOps.exif_transpose(background),
                                   args.height, args.anchor)
        with args.output.open("xb") as file:
            shot.save(file, format="PNG")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"stage={shot.size}, puppet_bounds={bounds}, origin=top-left")


if __name__ == "__main__":
    main()
