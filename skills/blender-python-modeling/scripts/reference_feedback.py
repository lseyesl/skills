"""Calibrate clean turnarounds and compare silhouettes of evaluated Blender meshes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

AXIS = {'front': (0, 1), 'left': (1, 1), 'right': (1, -1), 'back': (0, -1)}
H = 512


def digest(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, allow_nan=False), encoding='utf-8')


def normalized(mask, canvas=2 * H):
    box = mask.getbbox()
    if not box or box[3] - box[1] < 16:
        raise ValueError('Missing or tiny foreground. Check crop, background or alpha.')
    w = round((box[2] - box[0]) * H / (box[3] - box[1]))
    if not 1 <= w < canvas:
        raise ValueError('Check view crop and aspect ratio')
    dst = Image.new('L', (canvas, H))
    dst.paste(mask.crop(box).resize((w, H), Image.Resampling.NEAREST), (canvas // 2 - w // 2, 0))
    return dst, box


def edges(img, step=10):
    mask = np.asarray(img)
    rows = []
    for y in range(step // 2, H, step):
        xs = np.flatnonzero(mask[y])
        rows.append([y, int(xs[0]), int(xs[-1])] if len(xs) else [y, None, None])
    return rows


def prepare(image, out, views, threshold=32, cuts=None):
    out.mkdir(parents=True, exist_ok=True)
    im = ImageOps.exif_transpose(Image.open(image)).convert('RGBA')
    if len(set(views)) != len(views) or not views or set(views) - AXIS.keys():
        raise ValueError('Unique front/left/right/back views required')
    if cuts is None and len(views)>1:
        a = np.asarray(im, dtype='i')
        bg = np.median(a[:4], axis=(0,1))
        fg = a[:,:,3]>=128 if a[:,:,3].min()<32 else np.max(abs(a[:,:,:3]-bg[:3]),axis=2)>threshold
        cols = np.flatnonzero(fg.sum(0)<3)
        gaps = [g for g in np.split(cols,np.where(np.diff(cols)>1)[0]+1)
                if len(g)>3 and g[0]>0 and g[-1]<im.width-1]
        cuts = []
        for i in range(1,len(views)):
            x = round(i*im.width/len(views))
            nearby = [g for g in gaps if abs(g.mean()-x)<im.width/len(views)/3]
            cuts.append(round(float(max(nearby,key=len).mean())) if nearby else x)
    borders = [0, *(cuts if cuts is not None else
                    [round(i * im.width / len(views)) for i in range(1, len(views))]), im.width]
    if len(borders) != len(views)+1 or sorted(set(borders)) != borders:
        raise ValueError('Supply one strictly increasing cut per gap')
    target = {'sha256': digest(image), 'height': H, 'views': {}}
    for view, x, stop in zip(views, borders, borders[1:]):
        rgb = np.asarray(im.crop((x, 0, stop, im.height)), dtype='i')
        alpha = rgb[:, :, 3]
        bg = np.median(np.vstack((rgb[:4].reshape(-1, 4), rgb[-4:].reshape(-1, 4))), axis=0)
        use_alpha = alpha.min() < 32
        mask = alpha >= 128 if use_alpha else np.max(abs(rgb - bg)[:, :, :3], axis=2) > threshold
        raw = Image.fromarray(mask.astype('uint8') * 255).filter(ImageFilter.MedianFilter(3))
        norm, box = normalized(raw)
        norm.save(out / (view + '.png'))
        l, t, r, b = box
        s = (b - t) / H
        rows = [[round(t + y*s, 2), round(x+(l+r)/2+(a-H)*s, 2),
                 round(x+(l+r)/2+(z-H)*s, 2)] for y, a, z in edges(norm) if a is not None]
        target['views'][view] = dict(bbox=[l+x,t,r+x,b], source='alpha' if use_alpha else 'background',
                                     crop=[x,stop], sections=rows, touches_crop=l==0 or r==stop-x)
        print(view, 'bbox', [l+x,t,r+x,b], 'crop contact' if l==0 or r==stop-x else '')
    save(out / 'target.json', target)
    return target


def project(triangles, view):
    axis, sign = AXIS[view]
    xy = triangles[:, :, [axis, 2]] * [sign, -1]
    lo, hi = xy.min(axis=(0,1)), xy.max(axis=(0,1))
    span = hi - lo
    if not np.isfinite(span).all() or min(span) <= 0 or span[0] >= 8 * span[1]:
        raise ValueError('Degenerate geometry or excessive width')
    uv = np.rint((xy-lo) * ((H-1)/span[1])).astype(int)
    mask = Image.new('L', (int(uv[:,:,0].max())+1, H))
    draw = ImageDraw.Draw(mask)
    for row in uv.reshape(-1, 6).tolist():
        draw.polygon(row, fill=255)
    return normalized(mask, 8 * H if mask.width >= 2 * H else 2 * H)[0]


def compare(ref, model, view, step=10):
    a, b = np.asarray(ref)>0, np.asarray(model)>0
    iou = (a & b).sum() / (a | b).sum()
    rows = []
    for (y,l,r), (_,u,v) in zip(edges(ref,step), edges(model,step)):
        if l is None and u is None:
            continue
        missing = u is None or l is None
        dx = [None,None] if missing else [100*(u-l)/H, 100*(v-r)/H]
        rows.append(dict(view=view, y_pct=100*y/H, delta_lr_pct=dx,
                         error_pct=100.0 if missing else sum(map(abs,dx))/2))
    return float(iou), rows


def evaluate(target, triangles, out, previous=None, step=10):
    out.mkdir(parents=True, exist_ok=True)
    data = json.loads((target/'target.json').read_text(encoding='utf-8'))
    report = dict(reference=data['sha256'], step=step, views={}, rows=[])
    sig = hashlib.sha256((target/'target.json').read_bytes())
    for view in data['views']:
        path = target/(view+'.png')
        sig.update(path.read_bytes())
        ref = Image.open(path).convert('L')
        model = project(triangles, view)
        if model.width > ref.width:
            ref = ImageOps.expand(ref, ((model.width-ref.width)//2, 0))
        iou, rows = compare(ref, model, view, step)
        report['rows'].extend(rows)
        report['views'][view] = dict(iou=iou, mae_pct=float(np.mean([q['error_pct'] for q in rows])))
        overlay = np.array([[20,37,49],[255,149,77],[48,193,205],[211,221,222]],dtype='uint8')
        Image.fromarray(overlay[(np.asarray(ref)>0).astype(int)*2+(np.asarray(model)>0)]).save(out/(view+'.png'))
    report['calibration'] = sig.hexdigest()
    report['iou'] = float(np.mean([v['iou'] for v in report['views'].values()]))
    report['mae_pct'] = float(np.mean([v['mae_pct'] for v in report['views'].values()]))
    report['p90_pct'] = float(np.percentile([r['error_pct'] for r in report['rows']],90))
    if previous:
        prior = json.loads(previous.read_text(encoding='utf-8'))
        if (prior['calibration'],prior['step']) != (report['calibration'],step):
            raise ValueError('Cannot compare different calibration or sampling')
        before = {(r['view'],r['y_pct']):r['error_pct'] for r in prior['rows']}
        report['change_pct_points'] = report['mae_pct']-prior['mae_pct']
        for q in report['rows']:
            q['regression'] = q['error_pct'] - before.get((q['view'],q['y_pct']),0.)
    top = []
    for row in sorted(report['rows'], key=lambda q:-q['error_pct']):
        if all(q['view'] != row['view'] or abs(q['y_pct']-row['y_pct'])>6 for q in top):
            top.append(row)
        if len(top)==3:
            break
    report['priority'] = top
    report['worse'] = sorted([q for q in report['rows'] if q.get('regression',0)>0],
                             key=lambda q:-q['regression'])[:3]
    return report


def landmarks(target, triangles, labels):
    """Project matching model-world positions into each original reference crop."""
    data = json.loads((target/'target.json').read_text(encoding='utf-8'))
    low, high = triangles.min((0,1)), triangles.max((0,1))
    rows = []
    for mark in labels:
        if mark['source'] != 'observed':
            continue
        view = mark['view']
        axis, sign = AXIS[view]
        l,t,r,b = data['views'][view]['bbox']
        scale = (b-t)/(high[2]-low[2])
        pos = mark['world']
        pred = [(l+r)/2+sign*(pos[axis]-(low[axis]+high[axis])/2)*scale,
                t+(high[2]-pos[2])*scale]
        diff = np.asarray(pred)-mark['pixel']
        rows.append(dict(name=mark['name'],view=view,delta_px=diff.tolist(),
                         error_pct=float(np.linalg.norm(diff)*100/(b-t))))
    return sorted(rows,key=lambda r:-r['error_pct'])


def check(target, blend, out, previous=None, frame=1, step=10, objects=None, marks=None):
    with tempfile.TemporaryDirectory() as tmp:
        npz = Path(tmp)/'tri.npz'
        subprocess.run(['blender','-t','2','-b','--factory-startup','--disable-autoexec',
                        '--python-exit-code','1','-P',str(Path(__file__).with_name('reference_projection.py')),
                        '--',str(blend.resolve()),str(npz),str(frame)],check=True)
        with np.load(npz) as db:
            names = {str(db[k]):'tri_'+k[5:] for k in db.files if k.startswith('name_')}
            tri = np.concatenate([db[names[k]] for k in (objects or names)])
    if previous:
        prev = json.loads(previous.read_text(encoding='utf-8'))
        if (prev.get('objects'),prev.get('frame')) != (objects,frame):
            raise ValueError('Frame and object selection must match')
    result = evaluate(target,tri,out,previous,step)
    if marks:
        result['landmarks'] = landmarks(target,tri,json.loads(marks.read_text(encoding='utf-8')))
    result.update(blend_sha256=digest(blend),frame=frame,objects=objects)
    save(out/'feedback.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','blend_sha256','reference','calibration')}))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode',required=True)
    a = sub.add_parser('prepare')
    a.add_argument('image', type=Path)
    a.add_argument('out', type=Path)
    a.add_argument('--views',nargs='+',default=['front','left','back'])
    a.add_argument('--threshold',type=int,default=32)
    a.add_argument('--cuts',type=int,nargs='+')
    b = sub.add_parser('check')
    for key in ['target','blend','out']:
        b.add_argument(key,type=Path)
    b.add_argument('--previous',type=Path)
    b.add_argument('--frame',type=int,default=1)
    b.add_argument('--marks',type=Path)
    b.add_argument('--objects',nargs='+')
    args = vars(parser.parse_args())
    (prepare if args.pop('mode')=='prepare' else check)(**args)


if __name__ == '__main__':
    main()
