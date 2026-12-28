"""Offline cache and comparison guards. Run with Python outside Blender."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import modeling_pipeline as m


class PipelineTest(unittest.TestCase):
    def test_reuse_and_recheck(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            blend, old, new, actions = (root/name for name in ('model.blend','first','second','actions'))
            blend.write_bytes(b'first')
            m.write(root/'manifest.json', {'files':m.fingerprint(root,['model.blend'])})
            def project(target, path, out, *args):
                m.write(out/'feedback.json', {})
                row = dict(view='front',y_pct=22,error_pct=1)
                return dict(views={},priority=[row],rows=[row],blend_sha256=m.fit.digest(path),
                            mae_pct=1,iou=.9,worse=[])
            with patch.object(m.fit,'check',side_effect=project) as call:
                first = m.check(root,blend,old)
                self.assertEqual(first,m.check(root,blend,old))
                self.assertEqual(call.call_count,1)
                m.write(actions,{'unknown':'adjust'})
                with self.assertRaises(ValueError):
                    m.check(root,blend,new,old,actions=actions)
                m.write(actions,{'edge:front:22':'adjust rim'})
                second = m.check(root,blend,new,old,actions=actions)
                self.assertEqual(second['previous'],first['id'])
                self.assertEqual(second['recheck'][0]['action'],'adjust rim')
                with self.assertRaises(ValueError):
                    m.check(root,blend,new,old,frame=2)
                (old/'feedback.json').write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    m.check(root,blend,new,old)
                blend.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    m.check(root,blend,new)


if __name__ == '__main__':
    unittest.main()
