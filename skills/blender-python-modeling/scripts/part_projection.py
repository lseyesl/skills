"""Measure part contours in a shared orthographic body frame, on host Python."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion, distance_transform_edt

METRICS = ('error_pct', 'iou', 'center_pct', 'shape_pct')


def polygon(shape, points):
    """Even-odd fill, sampling the same pixel centres as the Blender worker."""
    height, width = shape
    mask = np.zeros(shape, bool)
    if points is None:
        return mask
    if len(points) < 3:
        raise ValueError('Need at least three vertices per target')
    x = (np.arange(width) + .5 - width/2) * 100/height
    y = (np.arange(height)[:, None] + .5) * 100/height
    for (u, v), (a, b) in zip(points, points[1:] + points[:1]):
        if v != b:
            mask ^= ((y > v) != (y > b)) & (x < u + (y-v)*(a-u)/(b-v))
    if not mask.any():
        raise ValueError('Empty target at chosen resolution')
    return mask


def edge(mask):
    return mask ^ binary_erosion(mask)


def distance(a, b):
    ea, eb = edge(a), edge(b)
    return (distance_transform_edt(~ea)[eb].mean() + distance_transform_edt(~eb)[ea].mean()) / 2


def compare(mask, target):
    unit = 100 / len(mask)
    points = [np.argwhere(m) for m in (mask, target)]
    centers = [p.mean(0) for p in points]
    delta = (centers[0] - centers[1]) * unit
    # Remove translation only for the secondary shape score, with padding to avoid clipping.
    local = []
    for p, center in zip(points, centers):
        canvas = np.zeros(tuple(2*s+1 for s in mask.shape), bool)
        canvas[tuple((p - np.floor(center).astype(int) + mask.shape).T)] = True
        local.append(canvas)
    return dict(error_pct=distance(mask, target)*unit, iou=float((mask & target).sum()/(mask | target).sum()),
                center_pct=float(np.linalg.norm(delta)), offset_xy_pct=delta[::-1].tolist(),
                shape_pct=distance(*local)*unit)


def evaluate(config, db, out):
    out.mkdir(parents=True, exist_ok=True)
    names = json.loads(str(db['names']))
    report = dict(bounds=db['bounds'].tolist(), frame=config.get('frame', 1), parts=[])
    for i, part in enumerate(config['parts']):
        rows = {}
        count = int(db['counts'][i])
        for view in config.get('views', ['front', 'side', 'back']):
            visible, isolated = db[f'{view}_{i}']
            target = polygon(visible.shape, part.get('targets', {}).get(view))
            status = ('missing' if not count else 'unresolved' if not isolated.any()
                      else 'occluded' if not visible.any() else 'ok' if target.any() else 'no_target')
            row = dict(status=status, visible_px=int(visible.sum()), isolated_px=int(isolated.sum()),
                       occlusion=float(1-visible.sum()/isolated.sum()) if isolated.any() else None,
                       overlay=f'{i:03d}-{view}.png', **dict.fromkeys(METRICS))
            if status == 'ok':
                row.update(compare(visible, target))
            rgb = np.full((*visible.shape, 3), (21, 26, 36), np.uint8)
            rgb[db[view]] = (68, 77, 91)
            rgb[isolated] = (162, 98, 185)
            rgb[visible] = (34, 190, 196)
            rgb[edge(target)] = (255, 200, 60)
            Image.fromarray(rgb).save(out/row['overlay'])
            rows[view] = row
        requested = part.get('targets', {})
        selected = [rows[v] for v in requested] if requested else list(rows.values())
        states = {r['status'] for r in selected}
        status = next(iter(states)) if len(states) == 1 else 'partial'
        result = dict(id=part['id'], status=status, objects=names[i], triangles=count, views=rows)
        for key in METRICS:
            values = [r[key] for r in selected if r[key] is not None]
            result[key] = float(np.mean(values)) if values else None
        report['parts'].append(result)
    (out/'parts.json').write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    return report


def analyze_many(blend, jobs):
    """Load a blend once. Each (config_path, output_dir) controls its frame and exclusions."""
    with tempfile.TemporaryDirectory() as tmp:
        tasks, outputs = [], []
        for path, out in jobs:
            config = json.loads(Path(path).read_text())
            views = config.get('views', ['front', 'side', 'back'])
            ids = [p['id'] for p in config['parts']]
            if not ids or len(set(ids)) != len(ids) or not views or len(set(views)) != len(views):
                raise ValueError('Need unique part ids and views')
            if not 8 <= config.get('resolution', 256) <= 4096:
                raise ValueError('Invalid resolution')
            for p in config['parts']:
                if set(p.get('targets', {})) - set(views):
                    raise ValueError('Target absent from views')
                for key in ('objects', 'prefixes', 'materials'):
                    if not isinstance(p.get(key, []), list) or not all(
                            isinstance(x, str) and x for x in p.get(key, [])):
                        raise ValueError(f'Expected list of nonempty names in {key}')
            tasks.append((config, str(Path(tmp)/f'{len(tasks)}.npz')))
            outputs.append(Path(out))
        manifest = Path(tmp)/'jobs.json'
        manifest.write_text(json.dumps(tasks))
        subprocess.run(['blender', '-b', '-t', '2', '--factory-startup', '--disable-autoexec',
                        str(Path(blend).resolve()), '--python-exit-code', '1', '-P',
                        str(Path(__file__).with_name('part_worker.py').resolve()), '--', str(manifest)], check=True)
        reports = []
        for (config, path), out in zip(tasks, outputs):
            with np.load(path) as db:
                reports.append(evaluate(config, db, out))
        return reports


def analyze(blend, config, out):
    return analyze_many(blend, [(config, out)])[0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('blend', 'config', 'out'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    analyze(args.blend, args.config, args.out)
