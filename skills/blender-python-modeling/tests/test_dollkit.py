"""Offline wardrobe and handoff regressions, without loading Blender or the kit."""
from pathlib import Path
import hashlib
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from dollkit_adapter import wardrobe
from shot_checks import bind_inputs, schedule


def part(name, slot, default=True, hidden=()):
    return dict(id=name, slot=slot, wornByDefault=default, objects=[name],
                file=name + '.glb', hidesWhenWorn=list(hidden))


class WardrobeTests(unittest.TestCase):
    def setUp(self):
        self.items = [part('Base', 'body'), part('Uniform', 'outfit', True, ['Base']),
                      part('Dress', 'outfit', False)]

    def test_switch_does_not_hide_inactive_targets(self):
        self.assertEqual(wardrobe(dict(items=self.items)), {'Uniform'})
        self.items[1]['wornByDefault'] = False
        self.items[2]['wornByDefault'] = True
        self.assertEqual(wardrobe(dict(items=self.items)), {'Base', 'Dress'})

    def test_slot_overrides(self):
        m = dict(items=self.items)
        self.assertEqual(wardrobe(m, {'outfit': 'Dress'}), {'Base', 'Dress'})
        self.assertEqual(wardrobe(m, {'outfit': None}), {'Base'})
        for overrides in ({'hair': None}, {'outfit':'Base'}, {'outfit':'missing'}):
            with self.assertRaises(ValueError):
                wardrobe(m, overrides)
        self.assertEqual(wardrobe(m), {'Uniform'})

    def test_ambiguous_or_unusable_package(self):
        for patch in (dict(wornByDefault=True), dict(wornByDefault='false'), dict(slot=''),
                      dict(id='Base'), dict(file='Uniform.glb'), dict(objects=['Base']),
                      dict(objects=[]), dict(hidesWhenWorn=['unknown']), dict(hidesWhenWorn=['Dress'])):
            items = self.items[:2] + [dict(self.items[-1], **patch)]
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                wardrobe(dict(items=items))
        with self.assertRaises(ValueError):
            wardrobe(dict(items=[self.items[2]]))

    def test_bind_only_for_declared_plan(self):
        result = {}
        bind_inputs(None, None, b'', {}, result)
        self.assertEqual(result, {})
        scene = SimpleNamespace(render=SimpleNamespace(fps=30, fps_base=1.001))
        who = dict(shot_id='S1', run_id='R1', model_sha256='3'*64)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/'scene.blend'
            f.write_bytes(b'model scene')
            bind_inputs(scene, f, b'v2', dict(character=who), result)
            self.assertEqual(result['scene_sha256'], hashlib.sha256(f.read_bytes()).hexdigest())
            self.assertEqual(result['plan_sha256'], hashlib.sha256(b'v2').hexdigest())
            self.assertAlmostEqual(result['source_fps'], 30/1.001)
            for patch in (dict(model_sha256='x'), dict(run_id=''), dict(shot_id=None)):
                with self.assertRaises(ValueError):
                    bind_inputs(scene, f, b'', dict(character=dict(who, **patch)), {})
            with self.assertRaises(ValueError):
                bind_inputs(scene, '', b'', dict(character=who), {})

    def test_subframe_coverage(self):
        self.assertEqual(schedule(dict(frames=[2,3],substeps=2)), [2,2.5,3])
        for sub in (0, 65, True):
            with self.assertRaises(ValueError):
                schedule(dict(frames=[2,3],substeps=sub))


if __name__ == '__main__':
    unittest.main()
