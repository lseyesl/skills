"""Host tests for visibility, missing data and revision alerts."""
import unittest
import numpy as np
from layer_feedback import assess, exposure


class LayerTests(unittest.TestCase):
    def test_proximity_is_not_visibility(self):
        d = np.full((3,100,100),np.inf)
        d[:,10:30] = np.array([0.,1.,0.])[:,None,None]
        d[:,30:50] = np.array([0.,0.,1.])[:,None,None]
        d[:,50:60] = np.array([-1.,1.,0.])[:,None,None]
        wrong,seam,_ = exposure(d)
        self.assertEqual(wrong.sum(),2000)
        self.assertEqual(seam.sum(),200)
        self.assertFalse(wrong[55].any())

    def test_order_and_unknown(self):
        spec = dict(frames=[1,12,25],limits={'front/chest':.1},boxes={'front':[]})
        stats = dict(front=dict(edge_deficit=.02))
        for i,f in enumerate(spec['frames']):
            stats[f'front_{f}_chest'] = dict(cover=[.02,.3,.1][i],outer_pixels=100)
        r = assess(stats,spec)
        self.assertTrue(r['layer_alert'])
        self.assertEqual(r['checks']['front_chest']['frame'],12)
        stats['front_12_chest']['cover'] = .08
        self.assertFalse(assess(stats,spec)['layer_alert'])
        for f in spec['frames']:
            stats[f'front_{f}_chest']['outer_pixels'] = 0
        with self.assertRaises(ValueError):
            assess(stats,spec)


if __name__=='__main__':
    unittest.main()
