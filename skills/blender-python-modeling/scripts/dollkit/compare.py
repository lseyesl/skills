#!/usr/bin/env python3
"""Put the drawing and the model side by side, same camera, same crop - the check that matters most.
usage: run.sh compare.py model.blend views.json out.png [--views front,side] [--box x0,y0,x1,y1] [--zoom 2]
--engine eevee looks closer to the final file but needs a graphics card to be quick; the default (cycles) is fast on any machine
rows of the picture: drawing / model / drawing with the model's outline in red.  Prints how well the silhouettes agree."""
import argparse, math, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dollkit      # adds the packages
import bpy, cv2, numpy as np
from mathutils import Matrix, Vector
from dollkit.io import imread, imwrite, jload
from dollkit.scene import key_light, stage
from dollkit.views import figure_mask

def camera(cfg, v, box):
    """a camera that sees exactly the pixels of `box`"""
    k, g = cfg['scale'], cfg['ground']; x0, y0, x1, y1 = box; a = math.radians(v['yaw']); d = cfg.get('dist'); eye = cfg.get('eye', 0); c = bpy.data.cameras.new('cmp'); o = bpy.data.objects.new('cmp', c); bpy.context.scene.collection.objects.link(o); c.sensor_fit = 'HORIZONTAL'; W = x1 - x0; right = Vector((math.cos(a), math.sin(a), 0)); back = Vector((math.sin(a), -math.cos(a), 0)); up = Vector((0, 0, 1))
    if d: c.lens = c.sensor_width * d / W; c.shift_x = ((x0 + x1) / 2 - v['cx']) / W; c.shift_y = (eye - (y0 + y1) / 2) / W; pos = back * d * k + up * (g - eye) * k; c.clip_start = d * k * .2; c.clip_end = d * k * 3
    else: c.type = 'ORTHO'; c.ortho_scale = W * k; pos = back * 20 + right * ((x0 + x1) / 2 - v['cx']) * k + up * (g - (y0 + y1) / 2) * k; c.clip_end = 60
    o.matrix_world = Matrix((right, up, back)).transposed().to_4x4(); o.matrix_world.translation = pos; return o

def render(cfg, v, box, zoom):
    sc = bpy.context.scene; o = camera(cfg, v, box); sc.camera = o; sc.render.resolution_x, sc.render.resolution_y = round((box[2] - box[0]) * zoom), round((box[3] - box[1]) * zoom); sc.render.resolution_percentage = 100; sc.render.film_transparent = True; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'; tmp = tempfile.mkdtemp(); f = os.path.join(tmp, 'v.png'); sc.render.filepath = f
    key_light(v['yaw'])
    bpy.ops.render.render(write_still=True); bpy.data.objects.remove(o); im = imread(f, cv2.IMREAD_UNCHANGED); shutil.rmtree(tmp, ignore_errors=True); return im

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('blend'); p.add_argument('views'); p.add_argument('out'); p.add_argument('--views', dest='only'); p.add_argument('--box'); p.add_argument('--zoom', type=float, default=1.5); p.add_argument('--engine', default='cycles'); p.add_argument('--samples', type=int, default=12); a = p.parse_args(); cfg = jload(a.views); img = cfg['image'] if os.path.isabs(cfg['image']) else os.path.join(os.path.dirname(os.path.abspath(a.views)), cfg['image']); ref = imread(img)
    if a.blend.endswith('.glb'): bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=os.path.abspath(a.blend)); stage()
    else: bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend))
    sc = bpy.context.scene
    if a.engine == 'cycles': sc.render.engine = 'CYCLES'; c = sc.cycles; c.device = 'CPU'; c.samples = a.samples; c.use_denoising = False; c.max_bounces = 2; c.transparent_max_bounces = 12; sc.view_settings.view_transform = 'Standard'
    cols = []
    for n in (a.only.split(',') if a.only else cfg['views']):
        v = cfg['views'][n]; box = [int(q) for q in a.box.split(',')] if a.box else v['box']; r = render(cfg, v, box, a.zoom); h, w = r.shape[:2]; d = cv2.resize(ref[box[1]:box[3], box[0]:box[2]], (w, h), interpolation=cv2.INTER_CUBIC); al = r[..., 3:] / 255.; m = (r[..., :3] * al + 255 * (1 - al)).astype(np.uint8)
        D, M = figure_mask(d[..., ::-1]), r[..., 3] > 127; con, _ = cv2.findContours(M.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); ov = cv2.addWeighted(d, .75, np.full_like(d, 255), .25, 0); cv2.drawContours(ov, con, -1, (40, 40, 230), max(1, round(a.zoom))); edge = cv2.distanceTransform((cv2.morphologyEx(D.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) == 0).astype(np.uint8), cv2.DIST_L2, 5); pts = np.concatenate(con)[:, 0] if con else np.zeros((1, 2), int); dev = edge[pts[:, 1], pts[:, 0]] / a.zoom
        print(f'{n:8s} silhouette overlap {(D & M).sum() / max((D | M).sum(), 1):.3f}   outline off by {np.mean(dev):.1f} px on average, {np.percentile(dev, 95):.1f} px at the worst 5 %'); cols.append(np.vstack([d, m, ov]))
    H = max(c.shape[0] for c in cols); imwrite(a.out, np.hstack([cv2.copyMakeBorder(c, 0, H - c.shape[0], 0, 6, cv2.BORDER_CONSTANT, value=(255, 255, 255)) for c in cols])); print('wrote', a.out)
if __name__ == '__main__': main()
