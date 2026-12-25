"""Scoped blockout review gates built on stage_guard; never an image-quality judge."""
import json
import math
from pathlib import Path
from stage_guard import file_input,fingerprint,run_stage,require_stage

METHODS={'primitives','box','surface','curve','sculpt','reuse'}
CHECK_KINDS={'structural','visual','functional'}


def resource_limits(plan,stage):
    from production_checks import triangle_budget
    if stage not in {'blockout','refine','delivery','reimport'}:raise ValueError('Unknown resource stage')
    budget=plan.get('resource_budget',{})
    if not isinstance(budget,dict):raise ValueError('resource_budget must be an object')
    required=budget.get('required',False)
    if type(required) is not bool:raise ValueError('Explicit resource required flag must be boolean')
    final=triangle_budget(budget.get('max_triangles'))
    coarse=triangle_budget(budget.get('blockout_max_triangles'))
    working=triangle_budget(budget.get('working_max_triangles'))
    # A consumer's final cap must not silently coarsen the reconstruction source.
    # Working caps are optional, explicit resource safeguards, not fidelity targets.
    delivery=stage in {'delivery','reimport'}
    if delivery and required and final is None:raise ValueError('This target requires a final triangle budget before delivery')
    if (any(v is not None for v in (final,coarse,working)) or required) and (not isinstance(budget.get('reason'),str) or not budget['reason'].strip()):
        raise ValueError('Resource limits require a target-derived rationale')
    area=budget.get('min_triangle_area',5e-13);closed=budget.get('require_closed',False)
    if type(area) not in (int,float) or not math.isfinite(area) or area<0 or type(closed) is not bool:
        raise ValueError('Invalid area tolerance or closed-surface requirement')
    limit=final if delivery else coarse if stage=='blockout' else working
    return {'max_triangles':limit,
        'require_closed':closed if stage!='blockout' else False,'min_triangle_area':area}


def _remember_view_text(seen, part, view, text, field):
    key = (part, ' '.join(text.split()).casefold())
    previous = seen.setdefault(key, view)
    if previous != view:
        raise ValueError(f'Repeated {field} for {part} across {previous} and {view}')


def _check_local_shapes(module):
    parts = module.get('reference_parts', {})
    if not isinstance(parts, dict) or ('reference_parts' in module and not parts):
        raise ValueError('reference_parts must map named parts to their control views')
    required = set()
    for part, views in parts.items():
        if not isinstance(part, str) or not part.strip() or not isinstance(views, list) or not views:
            raise ValueError('Each reference part needs a name and shape views')
        for view in views:
            if not isinstance(view, str) or not view.strip():
                raise ValueError('Invalid shape view for ' + part)
            required.add((part, view))
    criteria = {}
    covered = set()
    for check in module['checks']:
        if 'local_shape' in check:
            part = check['local_shape']
            view = check.get('view')
            if not isinstance(part, str) or check['kind'] != 'visual' or (part, view) not in required:
                raise ValueError('Local shape check needs a declared part and view: ' + check['id'])
            _remember_view_text(criteria, part, view, check['criterion'], 'criterion')
            covered.add((part, view))
    if required - covered:
        missing = ', '.join(part + '/' + view for part, view in sorted(required - covered))
        raise ValueError('Missing local shape check: ' + missing)


def _check_snapshot_source(source):
    if source.startswith("builtin:"):
        raise ValueError("Retired builtin: source_snapshot. Restore the original asset from the "
                         "pinned revision or backup, verify its hash, update the project path "
                         "and repeat lineage review. Do not substitute a new body.")


def load_plan(path):
    """Bind project-relative sources once, before passing the plan to later stages."""
    path = Path(path).resolve()
    plan = json.loads(path.read_text(encoding="utf-8"))
    for module in plan.get("modules", []):
        source = module.get("source_snapshot")
        if module.get("method") == "reuse" and isinstance(source, str) and source.strip():
            _check_snapshot_source(source)
            module["source_snapshot"] = str((path.parent / source).resolve())
    return validate_plan(plan)


def snapshot_path(module):
    source = module.get("source_snapshot")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Reuse requires a preserved source snapshot")
    _check_snapshot_source(source)
    return Path(source).resolve()


def reuse_sources(modules):
    return [file_input(snapshot_path(m)) for m in modules if m["method"] == "reuse"]


def validate_plan(plan):
    plan=plan() if callable(plan) else plan
    if plan.get('schema_version')!=1 or not isinstance(plan.get('task_id'),str) or not plan['task_id'].strip():raise ValueError('Plan needs schema_version=1 and task_id')
    resource_limits(plan,'blockout')
    modules=plan.get('modules')
    if not isinstance(modules,list) or not modules:raise ValueError('Plan requires modules')
    ids=set()
    for module in modules:
        ident=module.get('id')
        if not isinstance(ident,str) or not ident.strip() or ident in ids:raise ValueError('Missing/duplicate module ID')
        ids.add(ident)
        if module.get('method') not in METHODS or not isinstance(module.get('reason'),str) or not module['reason'].strip():raise ValueError('Explicit method and reason required: '+ident)
        names=module.get('objects')
        if not isinstance(names,list) or not names or any(not isinstance(n,str) or not n.strip() for n in names) or len(set(names))!=len(names):raise ValueError('Explicit unique object bindings required: '+ident)
        dependencies=module.get('depends_on',[])
        if not isinstance(dependencies,list) or any(not isinstance(n,str) for n in dependencies):raise ValueError('Invalid module dependencies')
        checks=module.get('checks')
        if not isinstance(checks,list) or not checks:raise ValueError('Explicit acceptance checks required: '+ident)
        check_ids=set()
        for check in checks:
            if not isinstance(check.get('id'),str) or not check['id'].strip() or check['id'] in check_ids:raise ValueError('Missing/duplicate check ID')
            check_ids.add(check['id'])
            if 'silhouette' in check and (check['silhouette'] is not True or check.get('kind') != 'visual'
                                          or not check.get('view') or 'local_shape' in check):
                raise ValueError('Silhouette needs a dedicated visual check with a view')
            if 'view' in check and (check.get('kind') != 'visual' or not isinstance(check['view'], str) or not check['view'].strip()):
                raise ValueError('A planned view needs a visual check and a named view')
            if check.get('kind') not in CHECK_KINDS or not isinstance(check.get('criterion'),str) or not check['criterion'].strip():raise ValueError('Check kind and criterion required')
        if not any(c['kind']=='visual' for c in checks):raise ValueError('A blockout needs actual visual inspection: '+ident)
        if 'control_views' in module:
            views = module['control_views']
            if not isinstance(views, list) or not views or any(not isinstance(v, str) or not v.strip() for v in views):
                raise ValueError('Declare the calibrated control views for module: ' + ident)
            covered = {check['view'] for check in checks if check.get('silhouette')}
            missing = set(views) - covered
            if missing:
                raise ValueError('Missing silhouette check for: ' + ', '.join(sorted(missing)))
        if 'build_steps' in module:
            steps = module['build_steps']
            if not isinstance(steps, list) or not steps:
                raise ValueError('build_steps needs an ordered list of construction steps')
            scheduled = set()
            for step in steps:
                if not isinstance(step, dict) or not isinstance(step.get('action'), str) or not step['action'].strip():
                    raise ValueError('Construction step needs an action: ' + ident)
                refs = step.get('check_ids')
                if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) or ref not in check_ids for ref in refs):
                    raise ValueError('Construction step needs existing check IDs: ' + ident)
                scheduled.update(refs)
            if scheduled != check_ids:
                raise ValueError('Unscheduled construction checks: ' + ', '.join(sorted(check_ids - scheduled)))
        _check_local_shapes(module)
        if 'world_dimensions' in module:
            dimensions=module['world_dimensions'];tolerance=module.get('dimension_tolerance')
            if not isinstance(dimensions,list) or len(dimensions)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in dimensions):raise ValueError('Invalid expected world dimensions')
            if type(tolerance) not in (int,float) or not math.isfinite(tolerance) or tolerance<0:raise ValueError('Explicit nonnegative dimension tolerance required')
        lineage = next((c for c in checks if c["id"] == "body-base-lineage"), None)
        if ident == plan.get("full_body_module") or lineage is not None:
            if module["method"] != "reuse" or not lineage or lineage["kind"] != "structural":
                raise ValueError("Full body requires reuse and a structural body-base-lineage check")
        if module["method"] == "reuse":
            source = snapshot_path(module)
            if not source.is_file() or not source.stat().st_size:
                raise ValueError(f"Missing or empty source_snapshot: {source}")
    if "full_body_module" in plan and (not isinstance(plan["full_body_module"], str)
                                       or plan["full_body_module"] not in ids):
        raise ValueError("full_body_module must name an existing module")
    for module in modules:
        if set(module.get('depends_on',[]))-ids or module['id'] in module.get('depends_on',[]):raise ValueError('Unknown/self module dependency')
    return plan


def select_modules(plan,scope):
    plan=validate_plan(plan)
    if not isinstance(scope,(list,tuple)) or not scope or len(set(scope))!=len(scope):raise ValueError('Explicit unique scope required')
    modules={m['id']:m for m in plan['modules']}
    if set(scope)-modules.keys():raise ValueError('Unknown scope')
    selected=set(scope);pending=list(scope)
    while pending:
        for dep in modules[pending.pop()].get('depends_on',[]):
            if dep not in selected:selected.add(dep);pending.append(dep)
    return [modules[key] for key in sorted(selected)]


def _review_inputs(plan,scope,review,state,dependencies):
    plan=validate_plan(plan)
    modules=select_modules(plan,scope)
    current=state(modules)
    if not isinstance(current,dict) or not current:raise ValueError('Actual nonempty blockout state required')
    return {'task_id':plan['task_id'],'plan_context':{k:v for k,v in plan.items() if k!='modules'},'scope':sorted(scope),'modules':modules,'state':current,
            'review':file_input(review),'gate':file_input(__file__),'reuse_sources':reuse_sources(modules),
            'dependencies':dependencies() if callable(dependencies) else dependencies or {}}


def review_signature(plan,scope,state,dependencies=None):
    plan=validate_plan(plan)
    modules=select_modules(plan,scope)
    return fingerprint({'task_id':plan['task_id'],'plan_context':{k:v for k,v in plan.items() if k!='modules'},'scope':sorted(scope),'modules':modules,
                        'state':state(modules),'reuse_sources':reuse_sources(modules),'gate':file_input(__file__),'dependencies':dependencies() if callable(dependencies) else dependencies or {}})


def _check_review(plan,scope,review,expected_signature):
    plan=validate_plan(plan)
    review=Path(review).resolve();data=json.loads(review.read_text())
    if data.get('schema_version')!=1 or data.get('task_id')!=plan['task_id'] or data.get('status')!='passed':raise ValueError('Review identity/status did not pass')
    if not isinstance(data.get('reviewer'),str) or not data['reviewer'].strip():raise ValueError('Identified reviewer required')
    if set(data.get('modules',{}))!=set(scope):raise ValueError('Review scope must match requested modules exactly')
    if data.get('inspection_signature')!=expected_signature:raise RuntimeError('Review was not made for the current blockout/plan/context; inspect again before recording')
    artifacts=[];modules={m['id']:m for m in plan['modules']}
    for ident in scope:
        result=data['modules'][ident]
        if result.get('unresolved_issues')!=[]:raise ValueError('Unresolved/undeclared issues: '+ident)
        expected={c['id']:c for c in modules[ident]['checks']};actual=result.get('checks',{})
        if set(actual)!=set(expected):raise ValueError('Missing/extra required checks: '+ident)
        findings = {}
        for key,check in actual.items():
            if check.get('status')!='passed' or not isinstance(check.get('finding'),str) or not check['finding'].strip():raise ValueError('Unreviewed/failed check: '+key)
            if expected[key]['kind']=='visual' and not check.get('view'):raise ValueError('Visual check needs view identification')
            if 'view' in expected[key] and check.get('view') != expected[key]['view']:
                raise ValueError('Review view differs from planned view: '+key)
            evidence=check.get('evidence')
            if not isinstance(evidence,list) or not evidence:raise ValueError('Actual evidence required: '+key)
            if expected[key].get('silhouette') and not any(ref.get('role') == 'silhouette_overlay' for ref in evidence):
                raise ValueError('Silhouette needs a registered contour overlay: ' + key)
            if 'local_shape' in expected[key] or expected[key].get('silhouette'):
                part = ('part', expected[key]['local_shape']) if 'local_shape' in expected[key] else ('silhouette', ident)
                _remember_view_text(findings, part, check['view'], check['finding'], 'finding')
            if 'local_shape' in expected[key] and not any(ref.get('role') == 'local_comparison' for ref in evidence):
                raise ValueError('Local shape needs a reference/model crop comparison: ' + key)
            for ref in evidence:
                path=(review.parent/ref['path']).resolve()
                if not path.is_relative_to(review.parent):raise ValueError('Evidence must stay within review artifact root')
                artifact=file_input(path)
                if artifact['sha256']!=ref.get('sha256'):raise RuntimeError('Evidence changed: '+str(path))
                artifacts.append(artifact)
    return {'passed':True,'scope':sorted(scope),'evidence':artifacts,'scope_note':'Recorded checks and freshness only; no automatic visual/fidelity approval'}


def make_review_draft(plan,scope,state,dependencies=None):
    plan=validate_plan(plan);select_modules(plan,scope)
    modules={m['id']:m for m in plan['modules']}
    return {'schema_version':1,'task_id':plan['task_id'],'status':'pending','reviewer':None,
            'inspection_signature':review_signature(plan,scope,state,dependencies),
            'modules':{ident:{'unresolved_issues':['Not inspected yet'],'checks':{
                c['id']:{**({'silhouette': True} if c.get('silhouette') else {}),**({'local_shape': c['local_shape']} if 'local_shape' in c else {}),'criterion':c['criterion'],'status':'unknown','finding':'','evidence':[],**({'view':c.get('view','')} if c['kind']=='visual' else {})}
                for c in modules[ident]['checks']}} for ident in scope}}


def record_blockout_review(receipt,plan,scope,review,state,dependencies=None):
    inputs=lambda:_review_inputs(plan,scope,review,state,dependencies)
    # Evidence hashes participate in inputs so image replacement also invalidates prior approval.
    def complete_inputs():
        result=inputs();signature=fingerprint({k:v for k,v in result.items() if k!='review'});result['inspection']=_check_review(plan,scope,review,signature);return result
    return run_stage(receipt,'blockout-review',complete_inputs,[],lambda:_check_review(plan,scope,review,review_signature(plan,scope,state,dependencies)),lambda result:result['passed'] is True)


def require_blockout_review(receipt,plan,scope,review,state,dependencies=None):
    def inputs():
        result=_review_inputs(plan,scope,review,state,dependencies);signature=fingerprint({k:v for k,v in result.items() if k!='review'});result['inspection']=_check_review(plan,scope,review,signature);return result
    return require_stage(receipt,'blockout-review',inputs)
