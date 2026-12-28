"""Run with python test_reference_feedback.py."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import reference_feedback as f


class ProjectionTests(unittest.TestCase):
    def test_calibration(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            im = Image.new('RGB',(300,120),'white')
            for x in (50,155,250):
                ImageDraw.Draw(im).rectangle((x-24,10,x+25,109),fill='black')
            im.save(p/'a.png')
            a = f.prepare(p/'a.png',p,list(('front','left','back')))
            self.assertEqual(a['views']['left']['bbox'],[131,10,181,110])
            tri = np.array([[[0,0,0],[1,1,0],[1,1,2]],[[0,0,0],[0,0,2],[1,1,2]]])
            baseline = f.evaluate(p,tri,p/'one')
            self.assertLess(baseline['mae_pct'],.3)
            f.save(p/'before.json',baseline)
            changed = f.evaluate(p,tri*[1.4,1,1],p/'two',p/'before.json')
            self.assertGreater(changed['change_pct_points'],4)
            self.assertTrue(changed['worse'])
            marks = [dict(name='mid',pixel=[51,60],world=[.5,.5,1],view='front',source='observed'),
                     dict(source='inferred')]
            result = f.landmarks(p,tri,marks)
            self.assertEqual(len(result),1)
            self.assertLess(result[0]['error_pct'],1)
            with self.assertRaises(ValueError):
                f.evaluate(p,tri,p/'three',p/'before.json',step=8)


if __name__ == '__main__':
    unittest.main()
