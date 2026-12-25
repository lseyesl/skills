"""GNM Head V4: compare native identities and fit a front orthographic reference."""
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import time

import numpy as np


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_points(rows, count):
    ids, pixels, held = [], [], []
    for name, row in rows.items():
        index, x, y, split = row
        if type(index) is not int or not 0 <= index < count or split not in ('fit', 'check'):
            raise ValueError(f'Invalid vertex or split: {name}')
        ids.append(index)
        pixels.append([x, y])
        held.append(split == 'check')
    xy = np.asarray(pixels, dtype=float)
    check = np.asarray(held, dtype=bool)
    if len(set(ids)) != len(ids) or not check.any() or (~check).sum() < 3:
        raise ValueError('Use distinct vertices, >=3 fit points and >=1 check point')
    if not np.isfinite(xy).all() or np.linalg.matrix_rank(xy[~check] - xy[~check].mean(0)) < 2:
        raise ValueError('Need finite coordinates and non-collinear fit points')
    return np.array(ids), xy, check


def project(points, target, train):
    """Fit uniform scale and translation only, without observing check targets."""
    x = points[:, :2] * [1., -1.]
    xc = x[train] - x[train].mean(0)
    denom = np.sum(xc * xc)
    if denom < 1e-14:
        raise ValueError('Degenerate projected points')
    scale = np.sum(xc * (target[train] - target[train].mean(0))) / denom
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError('Check front view, axes and landmark correspondence')
    offset = (target[train] - x[train] * scale).mean(0)
    return x * scale + offset, [float(scale), *offset.tolist()]


def optimize(mean, basis, initial, target, regularization, steps, radius):
    """Damped alternating camera/identity least squares in the landmark space."""
    if not np.isfinite([regularization, radius]).all() or min(regularization, radius) <= 0 or type(steps) is not int or steps < 1:
        raise ValueError('Positive regularization, identity radius and iteration budget required')
    # Solve in the smaller 2N observation space. Prior stays at the selected seed.
    mat = (basis[:, :, :2] * [1., -1.]).reshape(len(initial), -1).T
    seed = mean + np.einsum('i,ijk->jk', initial, basis)
    c = initial.astype(float).copy()
    history = []
    for iteration in range(steps + 1):
        points = mean + np.einsum('i,ijk->jk', c, basis)
        pixels, (s, dx, dy) = project(points, target, slice(None))
        error = np.linalg.norm(pixels - target, axis=1)
        history.append(dict(step=iteration, rms=float(np.mean(error**2)**.5),
                            distance=float(np.linalg.norm(c - initial))))
        if iteration == steps:
            break
        jac = s * mat
        rhs = (target - [dx, dy] - seed[:, :2] * [s, -s]).ravel()
        gram = jac @ jac.T
        def solve(penalty):
            return jac.T @ np.linalg.solve(gram + penalty * np.eye(len(rhs)), rhs)

        update = solve(regularization)
        if np.linalg.norm(update) > radius:
            # Increase the ridge penalty to enforce the L2 trust region.
            low, high = regularization, np.linalg.norm(jac.T @ rhs) / radius
            for _ in range(24):
                mid = (low + high) / 2
                if np.linalg.norm(solve(mid)) > radius:
                    low = mid
                else:
                    high = mid
            update = solve(high)
        candidate = initial + update
        if np.linalg.norm(candidate - c) < 1e-5:
            break
        c = candidate
    return c.astype('f'), history


def predict(image, output, api):
    """Optional official GMR inference. Preserve pose separately from neutral scoring."""
    import mediapy
    from gnm.prediction.models import catalog
    from gnm.prediction.predictors import gmr, landmarks
    from gnm.prediction.predictors.core import camera
    from gnm.prediction.predictors.detectors import iterative_detector
    rgb = mediapy.read_image(str(image))
    opts = dict(version=api.GNMMajorVersion.V4, variant=api.GNMVariant.HEAD)
    detector = landmarks.LandmarkModel.from_remote(**opts, preset=catalog.LandmarkModelPreset.VIT_LARGE)
    boxes = iterative_detector.IterativeDetector(model=detector).predict_from_image(rgb)
    if len(boxes) != 1:
        raise ValueError('GMR requires one unambiguous face, supply a single-face crop')
    model = gmr.GMRModel.from_remote(**opts, preset=catalog.GMRModelPreset.VIT_LARGE,
                                     signature='inference_with_camera_to_image')
    roi = model.roi_from_box(boxes[0])
    cam = camera.PinholeIntrinsics.from_image_sizes([rgb.shape[:2][::-1]])
    pred = model.predict_from_rois([rgb], [roi], camera_to_image=cam.crop([roi]))
    data = {k: np.asarray(getattr(pred, k)[0]) for k in
            ('identity', 'expression', 'rotations', 'translation')}
    np.savez(output / 'prediction.npz', **data)
    return data['identity']


def vector(value, shape):
    data = np.asarray(value, dtype='f')
    if data.shape != shape or not np.isfinite(data).all():
        raise ValueError(f'Expected finite array of shape {shape}')
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('weights', 'config', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--predict', action='store_true')
    args = p.parse_args()
    from gnm.shape import gnm_numpy, semantic_sampler as ss
    start = time.monotonic()
    cfg = json.loads(args.config.read_text(encoding='utf-8'))
    image = args.config.parent / cfg['image']
    hashes = dict(image=digest(image), config=digest(args.config), weights=digest(args.weights))
    for key in ('weights', 'image'):
        if cfg[key + '_sha256'] != hashes[key]:
            raise ValueError('Unexpected ' + key + ' for these vertex annotations')
    with np.load(args.weights) as w:
        if str(w['version']) != '4.0' or str(w['variant']) != 'head':
            raise ValueError('Expected V4.0 head')
        ids, xy, held = parse_points(cfg['points'], len(w['template_vertex_positions']))
        basis = w['vertex_identity_basis'][:, ids].astype(float)
    model = gnm_numpy.GNM.from_custom_file(str(args.weights))
    mean = model.template_vertex_positions[ids].astype(float)
    train = ~held
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    report = dict(hashes=hashes, gnm=version('google-gnm'), numpy=np.__version__,
                  config=cfg, scores={})
    neutral = np.zeros(model.identity_dim, dtype='f')
    seed = cfg['seed']
    if 'expression' in cfg:
        expr = ss.ExpressionSampler().sample_expression(
            ss.Expression[cfg['expression']], num_samples=1, rng=np.random.default_rng(seed))[0]
    else:
        expr = cfg.get('expression_vector', np.zeros(model.expression_dim))
    if 'expression' in cfg and 'expression_vector' in cfg:
        raise ValueError('Choose a sampled or explicit expression')
    expr = vector(expr, (model.expression_dim,))
    rotations = vector(cfg.get('rotations', np.zeros((model.num_joints, 3))), (model.num_joints, 3))
    translation = vector(cfg.get('translation', [0, 0, 0]), (3,))

    def save(name, coefficients):
        c = vector(coefficients, (model.identity_dim,))
        vertices = model(identity=c)
        posed = model(identity=c, expression=expr, rotations=rotations, translation=translation)
        if not np.isfinite(vertices).all() or not np.isfinite(posed).all():
            raise ValueError('Non-finite GNM output')
        projected, camera = project(vertices[ids], xy, train)
        err = np.linalg.norm(projected - xy, axis=1)
        score = dict(fit_px=float(np.mean(err[train]**2)**.5),
                     check_px=float(np.mean(err[held]**2)**.5), camera=camera,
                     errors_px=dict(zip(cfg['points'], err.tolist())))
        report['scores'][name] = score
        np.savez(out / (name + '.npz'), identity=c, expression=expr, rotations=rotations,
                 translation=translation, vertices=vertices, posed=posed, quads=model.quads,
                 uv=model.quad_uvs_udim)
        return score['fit_px']

    save('A', neutral)
    initial = neutral
    if 'semantic' in cfg:
        options = cfg['semantic']
        if type(options['count']) is not int or options['count'] < 1:
            raise ValueError('Positive candidate count required')
        samples = ss.IdentitySampler().sample_identity(
            ss.Gender[options['gender']], ss.Ethnicity[options['ethnicity']],
            num_samples=options['count'], rng=np.random.default_rng(seed))
        scores = [save(f'candidate_{i}', c) for i, c in enumerate(samples)]
        report['selected'] = int(np.argmin(scores))
        initial = samples[report['selected']]
    if 'identity' in cfg:
        if 'semantic' in cfg:
            raise ValueError('Choose semantic or explicit identity')
        initial = vector(cfg['identity'], (model.identity_dim,))
    save('B', initial)
    if not np.allclose(model(identity=initial)[ids], mean + np.einsum('i,ijk->jk', initial, basis),
                       rtol=0, atol=1e-6):
        raise ValueError('Neutral GNM basis does not match this model')
    fitted, report['history'] = optimize(mean[train], basis[:, train], initial, xy[train],
                                         cfg['regularization'], cfg['steps'], cfg['radius'])
    save('C', fitted)
    report['elapsed_abc'] = time.monotonic() - start
    path = out / 'scores.json'
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    if args.predict:
        save('D', predict(image, out, gnm_numpy))
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
