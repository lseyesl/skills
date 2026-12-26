"""Optional system Python suite. No model downloads or test character required."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE/'scripts'))
from ajian_features import ENGINE, features
from ajian_sequence import join
from movement.format import read
from movement.check import measure


class TestMotion(unittest.TestCase):
    def test_examples(self):
        for item in read(ENGINE/'examples/index.json'):
            data = read(ENGINE/item['path'])
            self.assertEqual(len(features(data)['data']), len(data['poses']))
        check = measure(read(ENGINE/'examples/sit.json'))
        self.assertIn('balance', [note['kind'] for note in check['found']])

    def test_sequence(self):
        spec = dict(clips=[dict(file='walk.json'),dict(file='run.json',overlap=10,yaw=45)])
        joined = join(spec,ENGINE/'examples')
        q = np.array(joined['poses'])[:,3:].reshape(-1,51,4)
        self.assertTrue(np.allclose(np.linalg.norm(q,axis=2),1))
        self.assertTrue(((q[1:]*q[:-1]).sum(2)>=0).all())
        spec['clips'][1]['file']='raise-cup.json'
        with self.assertRaises(ValueError):
            join(spec,ENGINE/'examples')

    def test_invalid_rotation(self):
        data = read(ENGINE/'examples/06-wave.json')
        data['poses'][0][3:7] = [0]*4
        with self.assertRaises(ValueError):
            features(data)

    def test_isolated_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/'take'
            cmd = [sys.executable,str(HERE/'scripts/ajian_motion.py'),'--output',str(dest)]
            def launch(*opts):
                return subprocess.run(cmd+list(opts),cwd=tmp,capture_output=True,
                                      env=dict(os.environ, AJIAN_NODE='missing-test-node'))
            self.assertEqual(launch('--example','09','--bvh').returncode,0)
            self.assertNotEqual(launch('--example','09').returncode,0)
            self.assertEqual(read(dest/'manifest.json')['samples'],241)
            self.assertEqual(read(dest/'features.json')['left'],[-1,0,0])
            self.assertIn(b'Node.js',launch('--input',str(ENGINE/'examples/06-wave.json')).stderr)


if __name__=='__main__':
    unittest.main()
