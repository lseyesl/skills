import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from output_review import sequence, decode


class Review(unittest.TestCase):
    def test_sequence(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            for f in ['001','002','3','099']:
                (folder / ('f'+f+'.png')).write_bytes(b'hold')
            (folder/'f003.png').touch()
            r = sequence(folder, 'f', 1, 4, 3)
            self.assertEqual(r['missing_or_empty'], [3,4])
            self.assertEqual(r['repeated_after_previous'], [2])
            self.assertEqual(len(r['stale_or_mispadded']), 2)
            self.assertEqual(sequence(folder, 'f', 1, 2, 3)['status'], 'pass')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Needs FFmpeg')
    def test_actual_decode(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'hold.mkv'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=160x90:r=24:d=1',
                            '-c:v','ffv1','-threads','1',str(path)], check=True)
            r = decode(path, 24, 24)
            self.assertEqual(r['status'],'pass')
            self.assertEqual(r['visual_review'],'pending')
            self.assertTrue(r['signals'])
            self.assertEqual(decode(path,24,23)['status'],'revise')
            self.assertEqual(decode(path,24,24,True)['status'],'revise')


if __name__ == '__main__':
    unittest.main()
