"""Screen placement uses visible pixels, so padding and a flat JPEG cannot distort a proof."""
from pathlib import Path
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_on_stage import compose


class StagePreviewTests(unittest.TestCase):
    def setUp(self):
        self.puppet = Image.new("RGBA", (20, 30))
        self.puppet.paste((220, 45, 40, 255), (4, 2, 8, 12))
        self.puppet.putpixel((0, 0), (255, 255, 255, 2))
        self.stage = Image.new("RGB", (64, 48), "black")

    def test_visible_height_and_bottom_center(self):
        image, bounds = compose(self.puppet, self.stage, 20, (31, 38))
        self.assertEqual(bounds, (27, 18, 35, 38))
        self.assertEqual(image.getpixel((28, 19)), (220, 45, 40, 255))
        self.assertEqual(image.getpixel((31, 38)), (0, 0, 0, 255))

    def test_partial_frame_preserves_stage_size(self):
        image, bounds = compose(self.puppet, self.stage, 20, (0, 10))
        self.assertEqual(bounds, (-4, -10, 4, 10))
        self.assertEqual(image.size, self.stage.size)
        self.assertEqual(image.getpixel((0, 0)), (220, 45, 40, 255))

    def test_unusable_input(self):
        with self.assertRaisesRegex(ValueError, "transparent background"):
            compose(self.stage, self.stage, 20, (30, 38))
        with self.assertRaisesRegex(ValueError, "no visible"):
            compose(Image.new("RGBA", (8, 8)), self.stage, 20, (30, 38))
        with self.assertRaisesRegex(ValueError, "outside"):
            compose(self.puppet, self.stage, 20, (120, 120))


if __name__ == "__main__":
    unittest.main()
