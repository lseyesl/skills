"""Analyze visible clothed surfaces on orthographic rays. No labels needed at runtime."""
import argparse
import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def ratio(a,b):
    return float(a/max(1,b))


def exposure(depth):
    front,outer,inner = depth
    overlap = np.isfinite(outer)&np.isfinite(inner)
    gap = np.subtract(outer,inner,out=np.zeros_like(outer),where=overlap)
    wrong = overlap & (front==inner) & (gap>.05)
    # Only local inversions near a change of order suggest a surface crossing.
    switch = nd.maximum_filter(overlap & (gap<0),5)
    seam = wrong & switch & (gap<len(front)*.035)
    return wrong,seam,gap


def load_view(root,meta,key):
    with np.load(root/(key+'.npz')) as z:
        ids,depth,normal,face = (z[k] for k in ('ids','depth','normal','face'))
    table = meta[key]['materials']
    rgb = np.asarray([m[2] for m in table]+[[1.,1.,1.]])[ids[0]]
    group = np.asarray([m[3] for m in table]+[0])[ids[0]]
    return depth,ids,normal,face,rgb,group


def compare(rgb,depth,normal,ref,bbox):
    h = len(rgb)
    l,u,r,b = bbox
    mid = (l+r)/2
    w = b-u
    patch = ref.crop((l,u,r,b)).convert('RGB')
    bg = Image.new('RGB',(w,w),'white')
    bg.paste(patch,(round(l-mid+w/2),0))
    target = np.array(bg.resize((h,h),Image.Resampling.LANCZOS))/255.
    fore = (target.min(2)<.89)
    valid = np.isfinite(depth[0])
    common = fore&valid
    area = fore.sum()
    def edge(x):
        return np.max(np.abs(x-nd.uniform_filter(x,(3,3,1))),axis=2)
    e,te = edge(rgb),edge(target)
    def blur(x):
        return nd.gaussian_filter(x,(h/110,h/110,0))
    color = np.abs(blur(target)-blur(rgb)).mean(2)
    reference_edge = (te>.05)&fore
    model_edge = (e>.05)&valid
    # Symmetric boundary support at three radii. Ignore isolated noisy pixels.
    def support(a,b):
        dist = nd.distance_transform_edt(~b)
        return np.array([np.exp(-.5*(dist[a]/(h*radius))**2).mean()
                         if a.any() and b.any() else 0 for radius in (.004,.01,.025)])
    rec = support(reference_edge,model_edge)
    prec = support(model_edge,reference_edge)
    strength = float(np.mean(2*rec*prec/(rec+prec+1e-9)))
    # Contrast energy matched without using absolute illumination.
    def contrast(image):
        return np.mean(np.abs(image-nd.gaussian_filter(image,(1.5,1.5,0))),2)
    corr = []
    for radius in (2,6,12):
        a,b = [nd.gaussian_filter(contrast(im),radius) for im in (target,rgb)]
        corr.append(float((a*b).sum()/max(float(np.sqrt((a*a).sum()*(b*b).sum())),1e-9)))
    # Compare local contrast deficits and excess asymmetry against the reference.
    def structure(im):
        v = contrast(im)
        return nd.gaussian_filter(v,h*.023)
    ve,vt = structure(rgb),structure(target)
    def similarity(a,b):
        return 2*(a*b).sum()/max(float((a*a+b*b).sum()),1e-9)
    row = np.arange(h)[:,None]/h
    mid = (row>.22)&(row<.79)
    mirror = lambda a: np.abs(a-a[:,::-1])
    asym = np.maximum(mirror(ve)-mirror(vt),0)
    bilateral = np.maximum(mirror(blur(rgb))-mirror(blur(target)),0)
    shoulder = (row>.17)&(row<.41)
    central = abs(np.arange(h)[None,:]/h-.5)<.18
    torso = shoulder&central
    local = dict(asymmetry=float(asym.sum()/max(ve.sum(),1e-9)),
                 color_asymmetry=ratio(bilateral.mean(2)[mid&central].sum(),area),
                 texture=float(similarity(ve,vt)),
                 layers=float(similarity(ve[torso],vt[torso])),
                 layer_color=ratio(color[torso].sum(),torso.sum()),
                 leg_color=ratio(color[mid&~shoulder&central].sum(),area),
                 edge_deficit=ratio((reference_edge&~nd.maximum_filter(model_edge,5)&mid).sum(),area))
    def near(mask,other):
        return ratio((mask & nd.maximum_filter(other,5)).sum(),mask.sum())
    return dict(**local,strength=strength,correlation=float(np.mean(corr)),iou=ratio(common.sum(),(fore|valid).sum()),
                color=ratio(color[fore|valid].sum(),area),
                edge_recall=near(reference_edge,model_edge),
                edge_precision=near(model_edge,reference_edge),
                detail=ratio(model_edge.sum(),area),
                roughness=ratio((edge(normal)>.14).sum(),area),
                contour=ratio((fore^valid).sum(),area))


def features(root,spec,ref):
    meta = read(root/'rays.json')
    h = spec['resolution']
    y,x = np.indices((h,h))+.5
    x,y = (x/h-.5),y/h
    stats,events = {},[]
    for view in spec['views']:
        for frame in spec['frames']:
            key = f'{view}_{frame}'
            depth,ids,normal,face,rgb,g = load_view(root,meta,key)
            valid = ids[0]>=0
            if frame==spec['frames'][0] and view in spec['boxes']:
                stats[view] = compare(rgb,depth,normal,ref,spec['boxes'][view])
            wrong,seam,gap = exposure(depth)
            for name,rect in spec['regions'].items():
                l,u,r,b = rect
                zone = (x>=l)&(x<r)&(y>=u)&(y<b)
                mask = zone & valid
                n = mask.sum()
                outer = (g==1)&zone
                inner = (g==2)&zone
                inv = wrong & zone
                near = inv & (gap<h*.035)
                outline = zone&np.isfinite(depth[1])
                dark = mask&(rgb.max(2)<.45)&(g==0)
                w = dict(outer_pixels=int(outline.sum()),outer=ratio(outer.sum(),n),inner=ratio(inner.sum(),n),
                         visible=ratio(outer.sum(),outline.sum()),
                         area=ratio(n,zone.sum()),cover=ratio(inv.sum(),outline.sum()),
                         close=ratio(near.sum(),outline.sum()),seam=ratio((seam&zone).sum(),h),
                         exposure=ratio(inv.sum(),n),dark=ratio(dark.sum(),zone.sum()))
                stats[key+'_'+name] = w
                if inv.any():
                    yy,xx = np.where(inv)
                    pick = np.argmin((yy-yy.mean())**2+(xx-xx.mean())**2+gap[inv]**2)
                    j,i = int(yy[pick]),int(xx[pick])
                    m = meta[key]
                    def hit(k):
                        pos = (np.array([i+.5-h/2,j+.5-h/2,depth[k,j,i]])/h
                               @ np.asarray(m['rot']).T*m['scale']+m['center'])
                        return dict(object=m['materials'][ids[k,j,i]][0],
                                    triangle=int(face[k,j,i]),point=pos.tolist())
                    events.append(dict(view=view,frame=frame,region=name,outer_hit=hit(1),inner_hit=hit(2),
                                       pixel=[i,j],gap_pct=float(gap[j,i]*100/h),**w))
    return stats,events


def assess(stats,spec):
    """These priors require named regions and a camera-right raised arm."""
    frames = spec['frames']
    rest,peak = frames[0],spec.get('peak',frames[-1])
    profile = spec.get('profile','ordered')
    checks = {}
    def test(label,view,frame,region,value,limit,reason):
        checks[label] = dict(issue_id='layer:'+label,view=view,frame=frame,region=region,
                             observed=float(value),limit=float(limit),status='review' if value>limit else 'clear',
                             reason=reason)
    if profile=='ordered':
        for key,limit in spec['limits'].items():
            view,region = key.split('/')
            if not any(stats[f'{view}_{f}_{region}']['outer_pixels'] for f in frames):
                raise ValueError(f'No projected outer layer in {key}, check selectors and bounds')
            worst = max(frames,key=lambda f:stats[f'{view}_{f}_{region}']['cover'])
            test(view+'_'+region,view,worst,region,stats[f'{view}_{worst}_{region}']['cover'],
                 limit,'内层遮挡外层，检查指定视区的层序和间距')
    elif profile in ('pauldron','cape'):
        seq = frames[:frames.index(peak)+1]
        if len(seq)<2:
            raise ValueError('Supply a distinct peak after rest')
        def at(view,frame,zone='shoulder'):
            return stats[f'{view}_{frame}_{zone}']
        a,b = at('angle',peak),at('front',peak)
        base = at('angle',rest)
        sleeve = [at('angle',f)['inner'] for f in seq]
        if profile=='pauldron':
            values = [min(l-m,r-m) for l,m,r in zip(sleeve,sleeve[1:],sleeve[2:])]
            if values:
                test('reversal','angle',seq[1+int(np.argmax(values))],'shoulder',max(values),.15,
                     '抬臂中袖面可见度突变，逐帧复查肩甲跟随')
            test('near','front',peak,'shoulder',b['close'],.18,'袖面近距离盖过肩甲，核对厚度与转轴')
            test('back','back',rest,'chest',at('back',rest,'chest')['exposure'],.12,
                 '后甲被内层覆盖，检查胸背甲与内衣深度')
            test('plate','angle',rest,'shoulder',1-base['outer'],.90,'肩甲可见面积偏小，检查层次和材质映射')
            test('overlap','angle',peak,'shoulder',min(a['cover']/.6,base['inner']/.45),1,
                 '静姿露袖且极姿肩甲被遮，复核甲片搭接')
        else:
            when = seq[1+int(np.argmax(sleeve[1:]))]
            test('sleeve','angle',when,'shoulder',max(sleeve[1:]),.35,'袖子在披肩区域暴露，检查开口和绑定')
            test('growth','angle',when,'shoulder',max(sleeve[1:])-sleeve[0],.07,
                 '抬臂后袖面暴露增加，检查披肩是否随臂变形')
            test('cape','front',peak,'shoulder',1-b['outer'],.865,'正面披肩覆盖偏少，检查侧缘和袖口')
        w = at('angle',peak,'wrist')['area']
        cutoff = .005 if profile=='pauldron' else .01
        if profile=='pauldron' and b['inner']>=.15:
            cutoff = 0.
        test('reach','angle',peak,'wrist',1-w,1-cutoff,'预期的手臂区域为空，检查抬臂方向及躯干遮挡')
    else:
        raise ValueError('Unknown profile')
    alerts = [k for k,v in checks.items() if v['status']=='review']
    deficit = float(np.mean([stats[k]['edge_deficit'] for k in spec['boxes']]))
    # Ordinal diagnostic only. No conversion to the blind visual score.
    return dict(checks=checks,layer_alert=any(k!='reach' for k in alerts),
                action_risk=bool(alerts) if profile!='ordered' else None,
                quality_index=100*(1-deficit-.01*bool(alerts)-.015*('reach' in alerts)),
                edge_deficit=deficit)


def illustrate(root,meta,view,frame):
    depth,ids,norm,face,rgb,_ = load_view(root,meta,f'{view}_{frame}')
    inv,seam,gap = exposure(depth)
    valid = ids[0]>=0
    overlay = rgb.copy()*.55
    overlay[~valid] = [.08,.12,.16]
    overlay[inv] = [1,.42,.14]
    overlay[seam] = [1,.03,.4]
    shade = np.clip(.5-depth[0]/len(rgb),0,1)
    normals = .5+.5*norm
    normals[~valid] = 0
    panel = np.hstack((rgb,overlay,np.repeat(shade[:,:,None],3,axis=2),normals))
    return Image.fromarray((panel.clip(0,1)*255).astype('B'))


def digest(p):
    with open(p,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def compile_kernel(target):
    subprocess.run(['cc','-O3','-shared','-fPIC',str(HERE/'layer_rays.c'),'-o',str(target),'-lm'],
                   check=True)


def validate(spec,reference):
    if not spec['boxes'] or not spec['regions']:
        raise ValueError('Provide reference boxes and measurement regions')
    if spec.get('profile','ordered')=='ordered' and not spec.get('limits'):
        raise ValueError('Provide at least one ordered view/region limit')
    if spec.get('peak',spec['frames'][-1]) not in spec['frames']:
        raise ValueError('Peak frame must be sampled')
    if any(not 0<=v<=1 for v in spec.get('limits',{}).values()):
        raise ValueError('Coverage limits are fractions')
    with Image.open(reference) as image:
        for view,(l,t,r,b) in spec['boxes'].items():
            if (view not in spec['views'] or not (0<=l<r<=image.width and 0<=t<b<=image.height)
                    or r-l>b-t):
                raise ValueError('Expected a portrait crop inside the reference')
    for l,t,r,b in spec['regions'].values():
        if not (-.5<=l<r<=.5 and 0<=t<b<=1):
            raise ValueError('Region outside rest canvas')


def analyze(blend,reference,config,out):
    start = time.perf_counter()
    spec = read(config)
    if spec.get('reference_sha256') and digest(reference)!=spec['reference_sha256']:
        raise ValueError('Wrong reference for this calibration')
    validate(spec,reference)
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        lib = root/'rays.so'
        compile_kernel(lib)
        subprocess.run(['blender','-t','1','-b','--factory-startup','--disable-autoexec',
                        str(blend.resolve()),'--python-exit-code','1','-P',str(HERE/'layer_worker.py'),
                        '--',str(config.resolve()),str(root),str(lib)],check=True)
        with Image.open(reference) as ref:
            stats,events = features(root,spec,ref)
        result = assess(stats,spec)
        meta = read(root/'rays.json')
        for label,c in result['checks'].items():
            sample = next((e for e in events if all(c[k]==e[k] for k in ('region','view','frame'))),None)
            if sample:
                c['sample'] = sample
        pairs = [('front',spec['frames'][0])] if 'front' in spec['views'] else []
        pairs += [(c['view'],c['frame']) for c in result['checks'].values() if c['status']=='review']
        pairs += [(v,spec.get('peak',spec['frames'][-1])) for v in spec['views']]
        pairs = list(dict.fromkeys(pairs))
        h = spec['resolution']
        img = Image.new('RGB',(4*h,len(pairs)*h))
        for j,(view,f) in enumerate(pairs):
            img.paste(illustrate(root,meta,view,f),(0,j*h))
        img.save(out/'layers.png')
        result.update(panels=pairs,stats=stats,events=events,blend=digest(blend),
                      config=digest(config),reference=digest(reference),seconds=time.perf_counter()-start)
        (out/'layers.json').write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=1),
                                       encoding='utf-8')
        return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['blend','reference','config','out']:
        parser.add_argument(name,type=Path)
    result = analyze(**vars(parser.parse_args()))
    print(json.dumps({k:result[k] for k in ['quality_index','layer_alert','action_risk','seconds']}))
