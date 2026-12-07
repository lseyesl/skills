"""Bounded coordinate search with immutable candidates and evidence-based rollback."""
import copy,json
from pathlib import Path
from .config import candidate,changed,dependencies
from .evaluation import compare


def landmark_defects(metrics, config):
    landmarks = metrics["landmarks"]
    target = config["validation"].get("landmark_target", .02)
    owners = {}
    for component, shape in config["shape"].items():
        for name in shape.get("landmarks", {}):
            owners.setdefault(name, set()).add(component)
    failing = {}
    diagnostics = []
    for point in landmarks.get("items", []):
        name = point["name"]
        if point.get("expected_in_comparison") and point["status"] != "measured":
            diagnostics.append({"landmark": name, "status": "not_evaluable",
                                "reason": point.get("reason", "missing_landmark_measurement"),
                                "next_action": "review_landmark_annotation_or_projection"})
        elif (landmarks["mean"] is not None and landmarks["mean"] > target
              and point["status"] == "measured" and point["error_normalized"] > target):
            failing[name] = owners.get(name, set())
    options = []
    for param in config["validation"].get("parameters", []):
        component = param["path"].split(".")[0]
        affected = dependencies(config, {component})
        if any(config["shape"][part].get("state") in ("locked", "approved") for part in affected):
            continue
        names = sorted(name for name, parts in failing.items() if len(parts) == 1 and parts & affected)
        if names:
            options.append({"component": component, "status": "needs_refinement", "goal": "landmarks",
                            "landmarks": names, "issues": ["landmark_threshold_not_met"],
                            "priority": config["shape"][component].get("priority", 1),
                            "parameter_candidates": [param], "requires_full_regeneration": False})
    mapped = {name for option in options for name in option["landmarks"]}
    for name in sorted(failing.keys() - mapped):
        diagnostics.append({"landmark": name, "status": "needs_diagnosis",
                            "reason": "no_unlocked_parameter_for_landmark",
                            "next_action": "review_landmark_mapping_or_edit_mesh"})
    if not failing and (landmarks["mean"] is None or landmarks["mean"] > target) and not diagnostics:
        diagnostics.append({"status": "needs_diagnosis", "reason": "no_actionable_landmark_measurements",
                            "next_action": "review_landmark_annotation_or_projection"})
    return sorted(options, key=lambda option: option["priority"]) + diagnostics


def defects(metrics,c):
    out=[];target=c['validation']['component_iou_target']
    for name,p in metrics['components'].items():
        state=c['shape'].get(name,{}).get('state','not_evaluable')
        paths=[v for v in c['validation'].get('parameters',[]) if v['path'].split('.')[0]==name]
        if p.get('status')=='not_evaluable':out.append({'component':name,'status':'not_evaluable','reason':p.get('reason'),'parameter_candidates':[]});continue
        if state in ['locked','approved']:out.append({'component':name,'status':state,'iou':p.get('iou'),'parameter_candidates':[]});continue
        if p['iou']<target:
            a=p['reference_bbox'];b=p['model_bbox'];issues=[]
            if b:
                if b[2]<a[2]*.94:issues.append('visible_region_too_narrow')
                if b[2]>a[2]*1.06:issues.append('visible_region_too_wide')
                if b[3]<a[3]*.94:issues.append('visible_region_too_short')
                if b[3]>a[3]*1.06:issues.append('visible_region_too_tall')
            out.append({'component':name,'status':'needs_refinement','issues':issues or ['boundary_mismatch'],'priority':c['shape'].get(name,{}).get('priority',1),'iou':p['iou'],'evidence':{'source':'visible part masks and calibrated front render','measured':True,'confidence':p.get('confidence')},'parameter_candidates':paths,'requires_full_regeneration':False})
    return sorted(out,key=lambda p:(p.get('priority',99),p.get('iou',1))) + landmark_defects(metrics,c)


def decide(before,after,c,component,structure_ok=True,*,landmark_names=()):
    d=compare(before,after);v=c['validation'];reasons=[]
    if not structure_ok:reasons.append('structure_failure')
    if d['global_iou'] < -v['regression_tolerance']:reasons.append('global_regression')
    # A missing measurement cannot improve a candidate by removing a comparison.
    lost_parts = {name for name, part in before["components"].items()
                  if "iou" in part and "iou" not in after["components"].get(name, {})}
    reasons.extend(f"component_measurement_lost:{name}" for name in sorted(lost_parts))
    for name,delta in d['components'].items():
        if (landmark_names or name!=component) and delta < -v['regression_tolerance']:reasons.append('component_regression:'+name)
    before_landmarks = {p["name"] for p in before["landmarks"].get("items", []) if p["status"] == "measured"}
    after_landmarks = {p["name"] for p in after["landmarks"].get("items", []) if p["status"] == "measured"}
    reasons.extend(f"landmark_measurement_lost:{name}" for name in sorted(before_landmarks - after_landmarks))
    for metric in ['mean','max']:
        a=before['landmarks'].get(metric);b=after['landmarks'].get(metric)
        if a is not None and b is not None and b-a>v['regression_tolerance']:reasons.append('landmark_regression:'+metric)
    if landmark_names:
        previous = {p["name"]: p["error_normalized"] for p in before["landmarks"]["items"]
                    if p["status"] == "measured"}
        observed = {p["name"]: p["error_normalized"] for p in after["landmarks"].get("items", [])
                    if p["status"] == "measured"}
        gain = sum(previous[name] - observed.get(name, previous[name]) for name in landmark_names) / len(landmark_names)
        before_mean = before["landmarks"]["mean"]
        after_mean = after["landmarks"]["mean"]
        crossed_target = after_mean is not None and after_mean <= v.get("landmark_target", .02) < before_mean
        if gain <= 0 or after_mean is None or after_mean >= before_mean or (
                gain < v["min_improvement"] and not crossed_target):
            reasons.append("no_significant_landmark_improvement")
    else:
        gain=d['components'].get(component,0)
        if gain<v['min_improvement']:reasons.append('no_significant_local_improvement')
    return {'accepted':not reasons,'reasons':reasons,'delta':d,'target_gain':gain}


def converged(metrics,c):
    v=c['validation'];measured=[p['iou'] for p in metrics['components'].values() if 'iou' in p]
    landmarks=metrics['landmarks']['mean']
    # Missing semantic evidence cannot be silently turned into a successful gate.
    unavailable=[p for p in metrics['components'].values() if p.get('status')=='not_evaluable']
    missing_landmarks = any(
        p.get("expected_in_comparison") and p["status"] != "measured"
        for p in metrics["landmarks"].get("items", [])
    )
    return bool(measured) and not unavailable and not missing_landmarks and metrics['global']['iou']>=v['global_iou_target'] and min(measured)>=v['component_iou_target'] and (landmarks is not None and landmarks<=v.get('landmark_target',.02))


def optimize(c,initial_metrics,initial_scene,out,run):
    """run(config, source_scene, affected_ids, candidate_dir) -> metrics, structure_ok."""
    folder=Path(out);folder.mkdir(parents=True,exist_ok=True);current=copy.deepcopy(c);metrics=initial_metrics;scene=Path(initial_scene)
    history=[];stop='iteration_limit';attempted=set();accepted=0
    (folder/'initial-config.json').write_text(json.dumps(c,indent=2))
    # Each round evaluates at most two bounded candidates for one component/parameter.
    for iteration in range(c['validation']['max_iterations']):
        if converged(metrics,current):stop='thresholds_met';break
        plan=defects(metrics,current)
        options=[(d,p) for d in plan if d['status']=='needs_refinement' for p in d['parameter_candidates'] if (d.get('goal','component'),p['path']) not in attempted]
        if not options:stop='no_actionable_unlocked_parameters';break
        defect,param=options[0];component=defect['component'];path=param['path'];key=path.split('.')[1]
        goal=defect.get('goal','component')
        attempted.add((goal,path));round_dir=folder/f'round-{iteration:02d}';round_dir.mkdir()
        (round_dir/'refinement_plan.json').write_text(json.dumps({'defect':defect,'selected_parameter':param,'source_scene':str(scene)},indent=2))
        best=None
        for sign in [-1,1]:
            proposed=candidate(current,path,sign*param['step']);target=round_dir/('minus' if sign<0 else 'plus')
            affected=dependencies(proposed,changed(current,proposed))
            if any(proposed['shape'][k].get('state') in ['locked','approved'] for k in affected):
                history.append({'iteration':iteration,'candidate':str(target),'accepted':False,'reasons':['locked_dependency']});continue
            try:
                m,ok=run(proposed,scene,sorted(affected),target)
                choice=decide(metrics,m,current,component,ok,landmark_names=defect.get('landmarks', ()))
            except (RuntimeError,ValueError,OSError) as exc:
                history.append({'iteration':iteration,'candidate':str(target),'accepted':False,'reasons':['candidate_failed'],'error':str(exc)});continue
            record={'iteration':iteration,'component':component,'goal':goal,'parameter':path,'before':current['shape'][component][key],'after':proposed['shape'][component][key],'candidate':str(target),**choice,'selected':False}
            history.append(record)
            if choice['accepted'] and (best is None or choice['target_gain']>best[0]):best=(choice['target_gain'],proposed,m,target,record)
        if best:
            _,current,metrics,target,record=best;scene=target/'scene.blend';record['selected']=True;accepted+=1
            attempted.clear()  # Coupled parameters can behave differently on the new accepted scene.
        # Rollback is retaining the last accepted immutable scene/config. Rejected
        # mesh edits never touch the accepted file; next candidate reopens it.
        (round_dir/'accepted-state.json').write_text(json.dumps({'scene':str(scene),'config':current,'accepted_iterations':accepted},indent=2))
    if converged(metrics, current):
        stop = 'thresholds_met'
    result={'stop_reason':stop,'accepted_iterations':accepted,'history':history,'scene':str(scene.resolve()),'config':current,'metrics':metrics,'scope':'Front-view bounded parameter search; 3D checks are separate. No learned semantic reconstruction.'}
    (folder/'optimization.json').write_text(json.dumps(result,indent=2));(folder/'final-config.json').write_text(json.dumps(current,indent=2));return result
