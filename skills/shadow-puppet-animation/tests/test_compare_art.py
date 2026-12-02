import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from compare_art import compare


class ArtReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / 'compare.png'
        self.takes = [self.root / 'before', self.root / 'after']
        for take, color in zip(self.takes, [(255, 0, 0), (0, 0, 255)]):
            clip = take / 'preview/clip-000'
            (clip / 'frames').mkdir(parents=True)
            (take / 'review.json').write_text(json.dumps(dict(clip='hold', start_frame=10, fps=24, frames=2)))
            (clip / 'poses.json').write_text('[{"frame":10},{"frame":11}]')
            im = Image.new('RGB', (8, 6))
            im.putpixel((3, 2), color)
            im.save(clip / 'frames/00000001.png')

    def test_native_crop_uses_shot_frame_numbers(self):
        compare(*self.takes, [11], (3, 2, 8, 6), self.out)
        with Image.open(self.out) as board:
            self.assertEqual(board.size, (10, 28))
            self.assertEqual(board.getpixel((0, 24)), (255, 0, 0))
            self.assertEqual(board.getpixel((5, 24)), (0, 0, 255))
        with self.assertRaises(FileExistsError):
            compare(*self.takes, [11], (3, 2, 8, 6), self.out)

    def test_refuses_changed_motion(self):
        (self.takes[1] / 'preview/clip-000/poses.json').write_text('[{"frame":10},{"frame":11,"angles":{"arm":5}}]')
        with self.assertRaisesRegex(ValueError, 'evaluated motion'):
            compare(*self.takes, [11], None, self.out)
        self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()
