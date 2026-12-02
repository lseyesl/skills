#!/usr/bin/env python3
"""Optional real Blender regression; uses a fresh temporary directory, never the open UI."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('create_demo', ROOT/'examples/create_demo.py')
demo = importlib.util.module_from_spec(spec); spec.loader.exec_module(demo)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='puppet-blender-smoke-') as temp:
        out = Path(temp); demo.create(out)
        # Exercise explicit external/absolute input paths in the Blender adapter too.
        static = json.loads((out/'static.json').read_text())
        static['parts'][0]['file'] = str(out/'panel.png')
        (out/'static.json').write_text(json.dumps(static))
        def run(argv):
            proc = subprocess.run([args.blender, '--background', *argv], capture_output=True, text=True)
            if proc.returncode:
                print(proc.stdout[-3000:]+proc.stderr[-3000:], file=sys.stderr)
                raise RuntimeError(f'Blender exited {proc.returncode}')
        # A cropped triangular decal touches two texture borders. Wrapping would
        # leak opaque texels into the empty opposite corner when downsampled.
        edge = Image.new('RGBA', (64, 64))
        ImageDraw.Draw(edge).polygon([(0, 0), (63, 0), (0, 63)], fill='red')
        edge.save(out/'edge.png')
        (out/'edge.json').write_text(json.dumps(dict(schema_version='1.0',
            coordinate_system='image-pixels-y-down', source_size=[128,128],
            parts=[dict(id='edge', file='edge.png', crop_origin=[32,32], pixel_size=[64,64])])) )
        # Same overlapping blue flap / red panel. Swap order, expose the empty
        # stage, then switch to another action whose keys use the normal stack.
        (out/'swaps.json').write_text(json.dumps(dict(fps=24, clips=[
            dict(id='swap', frames=[dict(frame=1), dict(frame=3, draw_order=['flap', 'panel']),
                                    dict(frame=5, draw_order=[])]),
            dict(id='reset', frames=[dict(frame=1), dict(frame=3)])
        ])))
        decals = json.loads((out/'manifest.json').read_text())
        decals.pop('nodes')
        for part in decals['parts']:
            part.pop('node')
        (out/'decals.json').write_text(json.dumps(decals))
        # Non-divisible native crop: the last three texels cover 0.75 logical
        # pixel. The opaque white paint and carved hole must stay on the hand.
        high = Image.new('RGBA', (191, 97), '#9e2211')
        pattern = ImageDraw.Draw(high)
        pattern.ellipse((40, 15, 70, 60), fill=(0, 0, 0, 0))
        pattern.rectangle((120, 15, 160, 55), fill='white')
        high.save(out/'high.png')
        (out/'high.json').write_text(json.dumps(dict(schema_version='1.0',
            coordinate_system='image-pixels-y-down', source_size=[128, 100],
            nodes=[dict(id='wrist', pivot_global=[36, 53])],
            parts=[dict(id='panel', node='wrist', file='high.png', crop_origin=[30, 40],
                        pivot_local=[6, 13], pixel_size=[191, 97], raster_scale=4)])))
        (out/'turn.json').write_text(json.dumps(dict(fps=24, clips=[dict(id='turn',
            frames=[dict(frame=1), dict(frame=5, angles={'wrist': 90})])])))
        reports = {}
        for label, manifest, motion in [('static', 'static.json', None), ('hierarchy', 'manifest.json', 'motion.json'), ('edge', 'edge.json', None), ('swaps', 'decals.json', 'swaps.json'), ('hires', 'high.json', 'turn.json')]:
            target = out/label
            cmd = ['--factory-startup', '-t', '2', '--python-exit-code', '1', '--python', str(ROOT/'scripts/blender_io.py'),
                   '--', '--manifest', str(out/manifest), '--out', str(target), '--render']
            if motion:
                cmd += ['--motion-plan', str(out/motion)]
            if label == 'hires':
                cmd += ['--resolution', '128', '100']
            run(cmd)
            if label == 'hires':
                with Image.open(target/'preview/clip-000-frame-00000001.png') as image:
                    assert image.getpixel((43, 49))[3] < 3
                    assert min(image.getpixel((65, 48))) > 249
                    assert image.getpixel((79, 50))[3] < 3
                with Image.open(target/'preview/clip-000-frame-00000005.png') as image:
                    assert image.getpixel((40, 60))[3] < 3
                    assert min(image.getpixel((41, 82))) > 249
                    assert image.getpixel((36, 98))[3] < 3
            if label == 'edge':
                with Image.open(target/'preview/rest.png') as rendered:
                    alpha = rendered.getchannel('A')
                    assert alpha.crop((40,40,48,48)).getextrema()[1] <= 1, 'texture wraps into transparent corner'
                    assert alpha.crop((19,19,24,24)).getextrema()[0] > 240, 'opaque triangle missing'
            if label == 'swaps':
                for clip, frame, expected in ((0, 1, 'blue'), (0, 3, 'red'), (0, 5, 'empty'), (1, 1, 'blue')):
                    with Image.open(target/'preview'/f'clip-{clip:03d}-frame-{frame:08d}.png') as image:
                        red, green, blue, alpha = image.getpixel((38, 30))
                        if expected == 'empty':
                            assert image.getchannel('A').getbbox() is None
                        else:
                            assert alpha > 240 and (red > blue) == (expected == 'red')
            report = json.loads((target/'io-report.json').read_text())
            assert report['visual_review'] == 'pending'
            assert bool(report['rig_name']) == bool(motion)
            run([str(target/'rig.blend'), '-t', '2', '--python-exit-code', '1', '--python', str(ROOT/'scripts/blender_io.py'),
                 '--', '--reopen-report', str(target/'io-report.json'), '--out', str(target/'reopen.json')])
            reports[label] = json.loads((target/'reopen.json').read_text())
        print(json.dumps(reports, indent=2))


if __name__ == '__main__':
    main()
