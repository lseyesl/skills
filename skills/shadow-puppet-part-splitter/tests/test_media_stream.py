"""Regression checks for Pillow-to-FFmpeg streaming and partial encodes."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import toolbox


class MediaStreamTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'requires FFmpeg')
    def test_mp4_order_alpha_padding_and_fractional_rate(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            frames = root / 'frames'
            frames.mkdir()
            Image.new('RGBA', (51, 49), (255, 0, 0, 128)).save(frames / 'f10.png')
            Image.new('RGB', (65, 65), 'white').save(frames / 'f2.png')
            config = dict(frames=frames, output=root/'out', fps=17.5, formats=['mp4', 'sheet'], background='black')
            report = toolbox.media(config)
            self.assertEqual(report['status'], 'ok')
            self.assertIn('mixed frame sizes padded at top-left', report['issues'])
            path = root/'out/animation.mp4'
            probe = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                        '-show_entries', 'stream=width,height,avg_frame_rate,nb_frames', '-of', 'json', str(path)])
            self.assertEqual(json.loads(probe)['streams'][0],
                             dict(width=66, height=66, avg_frame_rate='35/2', nb_frames='2'))
            raw = subprocess.check_output(['ffmpeg','-v','error','-i',str(path),'-threads','1',
                                          '-f','rawvideo','-pix_fmt','rgb24','pipe:1'])
            stride = 66 * 66 * 3
            first = Image.frombytes('RGB', (66, 66), raw[:stride])
            second = Image.frombytes('RGB', (66, 66), raw[stride:])
            self.assertGreater(min(first.getpixel((20,20))), 245)
            r, g, b = second.getpixel((20,20))
            self.assertLess(abs(r-128), 8)
            self.assertLess(max(g,b), 8)
            self.assertLess(max(second.getpixel((60,60))), 8)

    @unittest.skipUnless(os.name == 'posix', 'uses a shell encoder stub')
    def test_encoder_failure_preserves_old_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            frames = root/'frames'
            out = root/'out'
            frames.mkdir()
            out.mkdir()
            Image.new('RGB', (512, 512)).save(frames/'0.png')
            movie = out/'animation.mp4'
            movie.write_bytes(b'previous result')
            encoder = root/'fail'
            encoder.write_text('#!/bin/sh\necho "encoder error" >&2\nexit 2\n')
            encoder.chmod(0o755)
            report = toolbox.media(dict(frames=frames, output=out, formats=['mp4'], ffmpeg=str(encoder)))
            self.assertEqual(report['status'], 'partial')
            self.assertEqual(report['artifacts'], [])
            self.assertIn('encoder error', report['issues'][0])
            self.assertEqual(movie.read_bytes(), b'previous result')
            self.assertEqual(list(out.iterdir()), [movie])


if __name__ == '__main__':
    unittest.main()
