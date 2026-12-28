"""Offline Blender build, calibrated feedback and revision evidence."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import reference_feedback as fit

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def key(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False, encoding='utf-8') as tmp:
        json.dump(data, tmp, ensure_ascii=False, allow_nan=False, indent=1)
    os.replace(tmp.name, path)


def fingerprint(base, names):
    return {name: fit.digest(base/name) for name in names}


def valid(folder, hashes):
    return bool(hashes) and all(Path(name).name == name and (folder/name).is_file()
                                and fit.digest(folder/name) == value for name, value in hashes.items())


def prepare(image, cache, views=('front', 'left', 'back'), threshold=32, cuts=None):
    spec = dict(image=fit.digest(image), views=list(views), threshold=threshold,
                cuts=cuts, tool=fit.digest(HERE/'reference_feedback.py'))
    target = cache/key(spec)
    index = target/'manifest.json'
    if index.exists() and valid(target, read(index)['files']):
        return target
    fit.prepare(image, target, list(views), threshold, cuts)
    files = fingerprint(target, ['target.json']+[v+'.png' for v in views])
    write(index, dict(spec=spec, files=files))
    return target


def issues(report, parts):
    suggestions = []
    for p in parts:
        err = p.get('error_pct')
        suggestions.append(dict(issue_id='part:'+p['id'], status=p['status'],
                                error_pct=err, iou=p.get('iou'), center_pct=p.get('center_pct')))
    suggestions.sort(key=lambda x: (x['status']=='ok', -(x['error_pct'] or 0)))
    global_rows = [dict(issue_id='edge:'+r['view']+':'+str(r['y_pct']), **r)
                   for r in report['priority']]
    return (suggestions[:2] + global_rows + suggestions[2:])[:3]


def decisions(path, previous):
    if not path:
        return {}
    items = read(path)
    expected = {r['issue_id'] for r in previous['issues']}
    if set(items) != expected or not all(isinstance(v,str) and v.strip() for v in items.values()):
        raise ValueError('Record one action or reason per previous issue_id')
    return items


def check(target, blend, out, previous=None, config=None, actions=None, frame=1, step=10,
          layers=None, reference=None):
    out.mkdir(parents=True, exist_ok=True)
    if previous and previous.resolve()==out.resolve():
        raise ValueError('Keep previous output separate')
    manifest = out/'session.json'
    source = read(target/'manifest.json')
    if not valid(target, source['files']):
        raise ValueError('Stale calibration, rerun prepare')
    prior = read(previous/'session.json') if previous else {}
    part_hash = fit.digest(config) if config else None
    code = ['reference_feedback.py','reference_projection.py','modeling_pipeline.py']
    if config:
        code += ['part_projection.py']
        if (HERE/'part_worker.py').exists():
            code.append('part_worker.py')
        if read(config).get('frame',1) != frame:
            raise ValueError('Part and silhouette frames must match')
    if layers:
        code += ['layer_feedback.py','layer_worker.py','layer_rays.c']
        rules = read(layers)
        calibration = read(target/'target.json')
        if reference is None or fit.digest(reference)!=calibration['sha256']:
            raise ValueError('Reference mismatch')
        if rules['frames'][0]!=frame or any(
                calibration['views'][k]['bbox']!=b for k,b in rules['boxes'].items()):
            raise ValueError('Rest frame or view calibration mismatch')
    spec = dict(target=source['files'], frame=frame, step=step, parts=part_hash,
                tools=fingerprint(HERE,code))
    if layers:
        spec["layers"] = fit.digest(layers)
    if previous and (prior.get('state')!='ready' or prior['spec'] != spec or
                     not valid(previous,prior['files'])):
        raise ValueError('Stale or incomparable previous revision')
    responses = decisions(actions,prior) if previous else {}
    token = key([spec,fit.digest(blend),prior.get('id'),responses])
    if manifest.exists():
        old = read(manifest)
        if old.get('id')==token and old.get('state')=='ready' and valid(out,old['files']):
            return old
    state = dict(id=token,spec=spec,previous=prior.get('id'),started=time.time(),
                 state='running',responses=responses)
    write(manifest,state)
    try:
        with open(out/'projection.log','w',encoding='utf-8') as log, contextlib.redirect_stdout(log):
            result = fit.check(target,blend,out,previous/'feedback.json' if previous else None,
                               frame,step)
        parts = []
        names = ['feedback.json']+[k+'.png' for k in result['views']]
        if config:
            from part_projection import analyze
            parts = analyze(blend,config,out/'local')['parts']
            if not parts:
                raise ValueError('No registered parts')
            write(out/'parts.json',parts)
            names.append('parts.json')
        evidence = issues(result,parts)
        lookup = {'part:'+p['id']:p for p in parts}
        lookup.update({'edge:'+p['view']+':'+str(p['y_pct']):p for p in result['rows']})
        if layers:
            import layer_feedback
            report = layer_feedback.analyze(blend,reference,layers,out)
            names.extend(['layers.json','layers.png'])
            state['layers'] = {k:report[k] for k in ('action_risk','layer_alert','quality_index')}
            checks = list(report['checks'].values())
            lookup.update({c['issue_id']:c for c in checks})
            alerts = [c for c in checks if c['status']=='review']
            alerts.sort(key=lambda c:(c['issue_id']!='layer:reach',c['limit']-c['observed']))
            missing = [e for e in evidence if e.get('status')=='missing']
            evidence = (missing+alerts[:2]+[e for e in evidence if e not in missing])[:3]
        changes = []
        for old in prior.get('issues',[]):
            label = old['issue_id']
            cur = lookup.get(label,{})
            before,after = old.get('error_pct'),cur.get('error_pct')
            if label.startswith('layer:'):
                before,after = old['observed'],cur.get('observed')
            changes.append(dict(issue_id=label,before=before,after=after,
                                status=cur.get('status','observed' if cur else 'unknown'),
                                action=responses.get(label)))
        state.update(state='ready',blend=result['blend_sha256'],finished=time.time(),
                     files=fingerprint(out,names),issues=evidence,recheck=changes,
                     mae_pct=result['mae_pct'],iou=result['iou'],regressions=result['worse'])
        write(manifest,state)
        return state
    except Exception as exc:
        state.update(state='failed',error=str(exc))
        write(manifest,state)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['prepare','build','check'])
    parser.add_argument('--reference',type=Path,required=True)
    parser.add_argument('--cache',type=Path,required=True)
    parser.add_argument('--views',nargs='+',default=['front','left','back'])
    parser.add_argument('--cuts',type=int,nargs='+')
    parser.add_argument('--threshold',type=int,default=32)
    parser.add_argument('--frame',type=int,default=1)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--script',type=Path)
    parser.add_argument('--blend',type=Path)
    parser.add_argument('--previous',type=Path)
    parser.add_argument('--layers',type=Path)
    parser.add_argument('--parts',type=Path)
    parser.add_argument('--actions',type=Path)
    args = parser.parse_args()
    target = prepare(args.reference,args.cache,args.views,args.threshold,args.cuts)
    print('Target',target)
    if args.mode=='prepare':
        return
    if not args.output:
        parser.error('Supply --output')
    blend = args.blend
    if args.mode=='build':
        if not args.script or blend:
            parser.error('build requires --script and writes model.blend in --output')
        args.output.mkdir(parents=True,exist_ok=True)
        blend = args.output/'model.blend'
        if blend.exists() or (args.output/'model.glb').exists():
            raise FileExistsError('Use a fresh revision directory')
        subprocess.run(['blender','-t','2','-b','--factory-startup','--disable-autoexec',
                        '--python-exit-code','1','-P',str(args.script.resolve())],
                       cwd=args.output,check=True)
    if not blend:
        parser.error('check requires --blend')
    report = check(target,blend,args.output/'fit',args.previous/'fit' if args.previous else None,
                   args.parts,args.actions,args.frame,layers=args.layers,reference=args.reference)
    print(json.dumps({k:report[k] for k in ('mae_pct','iou','issues','recheck')},ensure_ascii=False))


if __name__=='__main__':
    main()
