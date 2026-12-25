"""Actual Inkscape group selection, registration, package integrity, and failure isolation."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from export_svg_parts import compatible_scale, export_parts, digest
from puppet import load_manifest


class RegisteredSVG(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.svg = self.root / 'actor with spaces.svg'
        self.svg.write_text('''<svg xmlns="http://www.w3.org/2000/svg" width="32" height="24">
            <g id="arm"><path d="M6 6h10v8H6z M9 8h3v3H9z" fill-rule="evenodd" fill="#fe3300"/></g>
            <g id="other"><rect width="32" height="24" fill="#0044bb"/></g></svg>''')
        self.manifest = self.root / 'example.json'
        self.config = self.root / 'sources.json'
        self.groups = {'arm': 'arm'}
        self.data = dict(schema_version='1.0', coordinate_system='image-pixels-y-down', source_size=[32,24],
            nodes=[dict(id='actor',pivot_global=[7,7])],
            parts=[dict(id='arm',node='actor',file='arm.png',crop_origin=[5,5],pixel_size=[12,10]),
                   dict(id='prop',file='prop.png',crop_origin=[20,10],pixel_size=[2,2])])
        Image.new('RGBA', (12,10), 'red').save(self.root/'arm.png')
        Image.new('RGBA', (2,2), 'green').save(self.root/'prop.png')
        self.out = self.root / 'derived'
        self.write_inputs()

    def write_inputs(self):
        self.manifest.write_text(json.dumps(self.data))
        self.config.write_text(json.dumps(dict(schema_version=1, layers=[
            dict(source=self.svg.name, groups=self.groups),
            dict(source='not-needed.svg', groups={'different': 'group'}, manifests=['another.json'])])))

    def export(self, scale=2):
        return export_parts(self.manifest, self.config, scale, self.out)

    @unittest.skipUnless(shutil.which('inkscape'), 'Inkscape CLI not installed')
    def test_registration_passthrough_and_binding(self):
        # Exercise an already compiled source; the old report belongs to the original pixels.
        self.data['compilation'] = {'report':'upstream.json'}
        self.write_inputs()
        self.root.joinpath('upstream.json').write_text(json.dumps(dict(status='pass',output_sha256={
            n:digest(self.root/n) for n in [self.manifest.name,'arm.png','prop.png']})))
        derived = self.export()
        self.assertEqual(derived.name, self.manifest.name)
        data = load_manifest(derived)
        arm, prop = data['parts']
        self.assertEqual((arm['crop_origin'],arm['pivot_local'],arm['pixel_size'],arm['raster_scale']),
                         ([5,5],[2,2],[24,20],2))
        with Image.open(self.out/arm['file']) as image:
            self.assertEqual(image.getpixel((4,4)), (254,51,0,255))
            self.assertEqual(image.getpixel((10,8))[3], 0)
        self.assertEqual(digest(self.out/prop['file']), digest(self.root/'prop.png'))
        report = json.loads((self.out/data['compilation']['report']).read_text())
        self.assertEqual(report['upstream_report_sha256'],digest(self.root/'upstream.json'))
        (self.out/arm['file']).write_bytes(b'changed after export')
        with self.assertRaisesRegex(ValueError,'hash|changed'):
            load_manifest(derived)

    @unittest.skipUnless(shutil.which('inkscape'), 'Inkscape CLI not installed')
    def test_cropped_art_is_rejected_without_partial_output(self):
        self.groups['arm'] = 'other'
        self.write_inputs()
        with self.assertRaisesRegex(ValueError,'exceed registered crop'):
            self.export()
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(shutil.which('inkscape'), 'Inkscape CLI not installed')
    def test_cropped_svg_is_registered_within_logical_canvas(self):
        self.svg.write_text('''<svg xmlns="http://www.w3.org/2000/svg" width="6" height="4">
            <g id="arm"><rect width="6" height="4" fill="#fe3300"/></g></svg>''')
        spec = json.loads(self.config.read_text())
        with self.assertRaisesRegex(ValueError, 'register its source_rect'):
            self.export()
        spec['layers'][0]['source_rect'] = [8, 8, 6, 5]
        self.config.write_text(json.dumps(spec))
        with self.assertRaisesRegex(ValueError, 'aspect ratio mismatch'):
            self.export()
        spec['layers'][0]['source_rect'] = [8, 8, 6, 4]
        self.config.write_text(json.dumps(spec))
        data = load_manifest(self.export())
        arm = data['parts'][0]
        with Image.open(self.out/arm['file']) as image:
            self.assertEqual(image.size, (24,20))
            self.assertEqual(image.getchannel('A').getbbox(), (6,6,18,14))
        self.assertEqual(arm['crop_origin'], [5,5])

    def test_raster_referenced_by_use_or_pattern_is_not_high_density_vector(self):
        cases = ('<use href="#thumb"/>', '<rect width="4" height="4" fill="url(#pattern)"/>',
                 '<g filter="url(#filter)"><circle r="3"/></g>')
        for content in cases:
            with self.subTest(content=content):
                self.svg.write_text(
                    '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="24"><defs>'
                    '<g id="thumb"><image href="preview.png"/></g>'
                    '<pattern id="pattern"><use href="#thumb"/></pattern>'
                    '<filter id="filter"><feImage href="preview.png"/></filter>'
                    f'</defs><g id="arm">{content}</g></svg>')
                with self.assertRaisesRegex(ValueError, 'raster or foreign'):
                    self.export()
                self.assertFalse(self.out.exists())

    @unittest.skipUnless(shutil.which('inkscape'), 'Inkscape CLI not installed')
    def test_use_of_vector_with_unrelated_image_layer(self):
        svg = self.svg.read_text()
        self.svg.write_text(svg.replace('<g id="arm">',
            '<g id="reference"><image width="8" height="8" href="arm.png"/></g>'
            '<defs><path id="patch" d="M6 6h4v4H6z"/></defs>'
            '<g id="arm"><use href="#patch"/>'))
        self.assertTrue(self.export().is_file())

    def test_duplicate_id_shared_by_group_and_non_group(self):
        self.svg.write_text(self.svg.read_text().replace('</svg>', '<path id="arm"/></svg>'))
        with self.assertRaisesRegex(ValueError, 'duplicate SVG ID'):
            self.export()

    def test_fractional_logical_dimensions_constrain_only_bound_parts(self):
        self.data['parts'][0].update(pixel_size=[7,5], raster_scale=2)
        Image.new('RGBA', (7,5), 'red').save(self.root/'arm.png')
        self.data['parts'][1].update(pixel_size=[5,3], raster_scale=3)
        Image.new('RGBA', (5,3), 'green').save(self.root/'prop.png')
        self.write_inputs()
        self.assertEqual(compatible_scale(self.manifest, self.config, 1), 2)
        self.assertEqual(compatible_scale(self.manifest, self.config, 2.1), 4)
        with self.assertRaisesRegex(ValueError, 'next compatible density: 2x'):
            self.export(1)
        self.assertFalse(self.out.exists())

        self.groups['prop']='other'
        self.write_inputs()
        self.assertEqual(compatible_scale(self.manifest, self.config, 1), 6)
        self.assertEqual(compatible_scale(self.manifest, self.config, 7), 12)
        del self.groups['prop']
        self.data['parts'][0].update(pixel_size=[8,6])
        Image.new('RGBA', (8,6), 'red').save(self.root/'arm.png')
        self.write_inputs()
        self.assertEqual(compatible_scale(self.manifest, self.config, 1), 1)

    def test_unknown_group(self):
        self.groups['arm']='missing'
        self.write_inputs()
        with self.assertRaisesRegex(ValueError,'expected one SVG group'):
            self.export()
        self.assertFalse(self.out.exists())

    def test_existing_directory_and_unavailable_tool(self):
        with patch('export_svg_parts.shutil.which',return_value=None):
            with self.assertRaisesRegex(ValueError,'Inkscape'):
                self.export()
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            self.export()
        self.assertEqual(list(self.out.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
