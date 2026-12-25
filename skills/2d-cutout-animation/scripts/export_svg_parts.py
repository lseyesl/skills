"""Rasterize registered SVG groups for an existing puppet and preserve logical coordinates."""
import argparse
import hashlib
import json
import math
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree as ET

from PIL import Image, ImageChops
from puppet import load_manifest
from puppet_core import asset, require


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def svg_size(root):
    units = {'': 1, 'px': 1, 'in': 96, 'cm': 96/2.54, 'mm': 96/25.4, 'pt': 96/72, 'pc': 16}
    lengths = []
    for axis in ('width', 'height'):
        text = root.get(axis, '').strip()
        match = re.fullmatch(r'([+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)([a-zA-Z]*)', text)
        if match and match[2] in units:
            lengths.append(float(match[1]) * units[match[2]])
    if len(lengths) != 2:
        values = root.get('viewBox', '').replace(',', ' ').split()
        require(len(values) == 4, 'SVG needs an intrinsic page size or a viewBox')
        lengths = [float(v) for v in values[2:]]
    require(all(math.isfinite(v) and v > 0 for v in lengths), 'invalid SVG page size')
    return lengths


SVG = '{http://www.w3.org/2000/svg}'
XLINK = '{http://www.w3.org/1999/xlink}'
URL = re.compile(r"""url\(\s*['"]?([^)'"]+)['"]?\s*\)""", re.IGNORECASE)


def verify_vector_group(root, group, ids, parents):
    """Follow paint servers, filters, masks, and use instances that contribute to this group."""
    seen = set()

    def follow(ref):
        ref = ref.strip()
        require(ref.startswith('#') and ref[1:] in ids,
                f'{group}: inline the referenced SVG resource before export: {ref[:80]}')
        visit(ids[ref[1:]])

    def paint_refs(element):
        for value in element.attrib.values():
            for ref in URL.findall(value):
                follow(ref)

    def visit(element):
        if element in seen:
            return
        seen.add(element)
        require(element.tag not in {SVG+'image', SVG+'feImage', SVG+'foreignObject'},
                f'{group}: raster or foreign content is not a vector source; keep it as a bitmap part')
        ref = element.get('href') or element.get(XLINK+'href')
        if ref and element.tag != SVG+'a':
            follow(ref)
        paint_refs(element)
        for child in element:
            if child.tag != SVG+'defs':
                visit(child)

    visit(ids[group])
    parent = parents.get(ids[group])
    while parent is not None:
        paint_refs(parent)
        parent = parents.get(parent)
    # A stylesheet can attach a paint server without a presentation attribute. Treat
    # those references conservatively; plain bitmap siblings remain independent layers.
    for style in root.iter(SVG+'style'):
        css = ''.join(style.itertext())
        require('@import' not in css.lower(), f'{group}: inline external styles before export')
        for ref in URL.findall(css):
            follow(ref)


def bindings(config, manifest_name, parts, page):
    spec = json.loads(config.read_text(encoding='utf-8'))
    require(isinstance(spec, dict) and spec.get('schema_version') == 1, 'expected SVG sources version 1')
    require(isinstance(spec.get('layers'), list), 'sources.layers must be a list')
    mapped = {}
    for layer in spec['layers']:
        require(isinstance(layer, dict), 'expected a source layer')
        if 'manifests' in layer:
            names = layer['manifests']
            require(isinstance(names, list) and all(isinstance(n, str) for n in names), 'invalid manifest names')
            if manifest_name not in names:
                continue
        source = asset(config.parent, layer.get('source'))
        groups = layer.get('groups')
        require(isinstance(groups, dict) and groups, f'{source.name}: expected part-to-group mapping')
        try:
            root = ET.parse(source).getroot()
        except ET.ParseError as exc:
            raise ValueError(f'{source}: invalid SVG XML: {exc}') from exc
        require(root.tag == '{http://www.w3.org/2000/svg}svg', f'{source}: expected an SVG document')
        rect = layer.get('source_rect', [0, 0, *page])
        require(isinstance(rect, list) and len(rect) == 4 and all(type(v) is int for v in rect),
                f'{source}: source_rect must contain four logical integers')
        x, y, width, height = rect
        require(x >= 0 and y >= 0 and width > 0 and height > 0
                and x + width <= page[0] and y + height <= page[1], f'{source}: source_rect outside canvas')
        sw, sh = svg_size(root)
        if 'source_rect' not in layer:
            require(math.isclose(sw, width) and math.isclose(sh, height),
                    f'{source}: SVG page differs from canvas; register its source_rect')
        require(math.isclose(sw/sh, width/height, rel_tol=1e-6), f'{source}: source_rect aspect ratio mismatch')
        ids = {}
        parents = {}
        for element in root.iter():
            key = element.get('id')
            if key:
                require(key not in ids, f'{source}: duplicate SVG ID {key!r}')
                ids[key] = element
            parents.update((child, element) for child in element)
        for part, group in groups.items():
            require(part in parts and part not in mapped, f'{part}: unknown or multiply bound part')
            require(isinstance(group, str) and group in ids and ids[group].tag == SVG+'g',
                    f'{source}: expected one SVG group with ID {group!r}')
            verify_vector_group(root, group, ids, parents)
            mapped[part] = source, group, rect
    require(mapped, f'no SVG source groups selected for {manifest_name}')
    return mapped


def rasterize(executable, source, group, rect, crop, scale, temporary, destination):
    left, top, width, height = rect
    subprocess.run([executable, str(source), '--export-area-page', f'--export-id={group}',
                    '--export-id-only', f'--export-width={width * scale}',
                    f'--export-filename={temporary}'], check=True, capture_output=True)
    with Image.open(temporary) as image:
        require(image.size == (width * scale, height * scale), f'{group}: unexpected exported page size')
        rgba = image.convert('RGBA')
    # A wrong group or shifted drawing must not silently disappear beyond its registered crop.
    bounds = rgba.getchannel('A').getbbox()
    require(bounds is not None, f'{source.name}#{group}: empty group')
    x, y, right, bottom = crop
    x, right = x-left*scale, right-left*scale
    y, bottom = y-top*scale, bottom-top*scale
    require(x <= bounds[0] and y <= bounds[1] and bounds[2] <= right and bounds[3] <= bottom,
            f'{source.name}#{group}: pixels {bounds} exceed registered crop {crop} at {scale}x')
    rgba.crop((x, y, right, bottom)).save(destination)
    temporary.unlink()


def read_inputs(manifest, config):
    data = load_manifest(manifest)  # Verify compiled input hashes and native texture dimensions.
    mapped = bindings(config, manifest.name, {p['id'] for p in data['parts']}, data['source_size'])
    return data, mapped


def next_scale(parts, mapped, minimum):
    require(type(minimum) in (int, float) and minimum > 0
            and (type(minimum) is int or math.isfinite(minimum)), 'minimum density must be positive and finite')
    multiple = 1
    for part in parts:
        if part['id'] in mapped:
            density = part.get('raster_scale', 1)
            for length in part['pixel_size']:
                denominator = density // math.gcd(length, density)
                multiple = math.lcm(multiple, denominator)
    return ((math.ceil(minimum) + multiple - 1) // multiple) * multiple


def compatible_scale(manifest_path, sources_path, minimum):
    """Find the lowest integer density that preserves the logical extents of every mapped SVG part."""
    data, mapped = read_inputs(Path(manifest_path).resolve(), Path(sources_path).resolve())
    return next_scale(data['parts'], mapped, minimum)


def export_parts(manifest_path, sources_path, scale, output_dir):
    """Return the derived manifest path. The source package and any existing output stay intact."""
    require(type(scale) is int and scale > 0, 'scale must be a positive integer')
    manifest = Path(manifest_path).resolve()
    config = Path(sources_path).resolve()
    output = Path(output_dir).absolute()
    if os.path.lexists(output):
        raise FileExistsError(f'choose a new output directory: {output}')
    data, mapped = read_inputs(manifest, config)
    compatible = next_scale(data['parts'], mapped, scale)
    require(scale == compatible,
            f'{scale}x gives a non-integral target pixel size; next compatible density: {compatible}x')
    executable = shutil.which('inkscape')
    if not executable:
        raise ValueError('SVG export requires Inkscape on PATH')
    report_name = 'svg-export-report.json'
    require(manifest.name != report_name, f'reserved output filename: {report_name}')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as workspace:
        work = Path(workspace)
        bundle = work / 'bundle'
        (bundle / 'parts').mkdir(parents=True)
        page = data['source_size']
        source_hashes = {
            (str(src.relative_to(config.parent)) if src.is_relative_to(config.parent) else str(src)): digest(src)
            for src in sorted({src for src, _, _ in mapped.values()})
        }
        report = dict(kind='registered-svg-raster-export', status='pass', source_manifest_sha256=digest(manifest),
                      sources_sha256=digest(config), svg_sha256=source_hashes, scale=scale,
                      validation_scope='file integrity, decoded dimensions, registered crop and mask consistency',
                      visual_review='pending')
        if data.get('compilation'):
            report['upstream_report_sha256'] = digest(asset(manifest.parent, data['compilation']['report']))
        for i, part in enumerate(data['parts']):
            original = asset(manifest.parent, part['file'])
            name = part['id']
            binding = mapped.get(name)
            part['file'] = f'parts/{i:04d}' + ('.png' if binding else original.suffix)
            destination = bundle / part['file']
            if binding:
                source, group, rect = binding
                old = part.get('raster_scale', 1)
                w, h = part['pixel_size']
                w, h = w * scale // old, h * scale // old
                x, y = [n * scale for n in part['crop_origin']]
                require(x >= 0 and y >= 0 and x+w <= page[0]*scale and y+h <= page[1]*scale,
                        f'{name}: registered crop lies outside SVG page')
                try:
                    rasterize(executable, source, group, rect, (x, y, x+w, y+h), scale,
                              work / 'page.png', destination)
                except subprocess.CalledProcessError as exc:
                    message = exc.stderr.decode(errors='replace').strip()
                    raise ValueError(f'{source.name}#{group}: Inkscape failed: {message}') from exc
                part.update(pixel_size=[w, h], raster_scale=scale)
            else:
                shutil.copyfile(original, destination)
            if part.get('inferred_region_mask'):
                mask = asset(manifest.parent, part['inferred_region_mask'])
                part['inferred_region_mask'] = f'parts/{i:04d}-mask.png'
                target = bundle / part['inferred_region_mask']
                if binding:
                    with Image.open(mask) as image:
                        registered = image.resize(tuple(part['pixel_size']), Image.Resampling.NEAREST)
                    with Image.open(destination) as texture:
                        support = texture.getchannel('A').point(lambda a: 255 if a else 0)
                    ImageChops.multiply(registered, support).save(target)
                else:
                    shutil.copyfile(mask, target)
        data['compilation'] = {'report': report_name}
        derived = bundle / manifest.name
        derived.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        report['output_sha256'] = {p.relative_to(bundle).as_posix(): digest(p) for p in sorted(bundle.rglob('*')) if p.is_file()}
        (bundle / report_name).write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        load_manifest(derived)
        if os.path.lexists(output):
            raise FileExistsError(output)
        bundle.rename(output)
    return output / manifest.name


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--sources', type=Path, required=True)
    p.add_argument('--scale', type=int, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    try:
        print(export_parts(args.manifest, args.sources, args.scale, args.output))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        p.exit(2, f'{exc}\n')
