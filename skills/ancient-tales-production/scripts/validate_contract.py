"""Offline handoff validation/preflight; never grants approval or runs a backend."""
import argparse
import importlib.util
import json
import math
import os
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

SKILL = Path(__file__).resolve().parents[1]
PIPELINE = SKILL.parent / 'ancient-tales-pipeline' / 'scripts'


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


assets = load_module('handoff_asset_contract', PIPELINE / 'asset_contract.py')


def routes():
    return json.loads((SKILL / 'references/routes.json').read_text(encoding='utf-8'))['routes']


def evidence(root, ref):
    if not isinstance(ref, dict):
        raise ValueError('Evidence needs path and sha256')
    path = assets.relative_file(root, assets.text_field(ref, 'path'))
    if not path.is_file() or assets.file_sha(path) != ref.get('sha256'):
        raise ValueError('Missing/changed evidence: ' + str(path))
    return path


def validate_review(review):
    if not isinstance(review, dict):
        raise ValueError('Review must be an object')
    gate, scope = review.get('gate'), review.get('review_scope')
    if gate not in {'gate-4', 'gate-5'} or scope != ('sample' if gate == 'gate-4' else 'full-film'):
        raise ValueError('Gate/review_scope mismatch')
    if gate == 'gate-5':
        assets.text_field(review, 'locale')
    master, actual = review.get('master_timeline'), review.get('timeline')
    def timeline(rows):
        if not isinstance(rows, list) or not rows:
            raise ValueError('Timeline must contain shots')
        result = {}
        for row in rows:
            shot = assets.text_field(row, 'shot_id')
            if shot in result or type(row.get('frames')) is not int or row['frames'] < 1:
                raise ValueError('Duplicate shot or invalid frames')
            result[shot] = row['frames']
        return result
    expected, rendered = timeline(master), timeline(actual)
    if type(review.get('fps')) is not int or review['fps'] < 1:
        raise ValueError('Invalid fps')
    if scope == 'sample' and not 3 <= len(rendered) <= 5:
        raise ValueError('Gate 4 requires 3-5 sample shots')
    if scope == 'full-film' and list(rendered) != list(expected):
        raise ValueError('Full-film review must cover all shots in master order')
    if any(shot not in expected or frames != expected[shot] for shot, frames in rendered.items()):
        raise ValueError('Shot identity/duration differs from locked master')
    if scope == 'sample' and list(rendered) != [shot for shot in expected if shot in rendered]:
        raise ValueError('Sample shots must follow locked master order')
    if type(review.get('total_frames')) is not int or review['total_frames'] != sum(rendered.values()):
        raise ValueError('Review total_frames differs from timeline')
    for field in ('director_review_status', 'director_taste_review_status'):
        if review.get(field) != 'pass':
            raise ValueError('Review is not passed: ' + field)


def preflight(root, route, contract):
    runtime = load_module('handoff_runtime', PIPELINE / 'runtime.py')
    lock = runtime.read(root / 'skills.lock.json')
    if set(lock) == {'source_repository'}:
        repository = 'https://github.com/lseyesl/skills'
        if lock['source_repository'] != repository:
            raise ValueError('Unexpected floating Skills repository')
        link = root / '.agents/skills'
        skill_root = link.resolve()
        if link.parent.is_symlink() or not link.is_symlink() or skill_root != SKILL.parent:
            raise ValueError('Run the validator from the project linked Skills checkout')
        source = skill_root.parent
        try:
            checkout = runtime.git_bytes(source, 'rev-parse', '--show-toplevel').decode('utf-8').strip()
            origin = runtime.git_bytes(source, 'remote', 'get-url', 'origin').decode('utf-8').strip()
        except subprocess.CalledProcessError as exc:
            raise ValueError('Floating Skills link must point to a Git checkout with an origin') from exc
        if Path(checkout).resolve() != source or skill_root.name != 'skills':
            raise ValueError('Floating Skills link must point to the checkout skills directory')
        if origin.rstrip('/').removesuffix('.git') not in (
            repository, 'git@github.com:lseyesl/skills', 'ssh://git@github.com/lseyesl/skills',
        ):
            raise ValueError('Unexpected floating Skills origin')
        registry = runtime.safe(source, 'skills.json')
        catalog = runtime.dependencies.validate_registry(runtime.read(registry))
        for name in runtime.dependencies.resolve(['ancient-tales-production', *route['skills']], catalog):
            entry = runtime.safe(skill_root, f'{name}/SKILL.md')
            if not entry.is_file() or not entry.read_text(encoding='utf-8').strip():
                raise ValueError('Missing or empty route Skill: ' + name)
    else:
        runtime.skills(SimpleNamespace(project=str(root), action='check', source=None))
        locked = {entry['name'] for entry in lock['skills']}
        if not set(route['skills']).issubset(locked):
            raise ValueError('Selected route Skills are not installed and locked')
    capabilities = contract.get('capabilities', {})
    if not isinstance(capabilities, dict):
        raise ValueError('Capabilities must be an object')
    needed = list(route['external'])
    if contract['route_id'] == 'humanoid-motion' and contract['motion_mode'] in ('native', 'external'):
        needed = ['NumPy'] if contract['motion_mode'] == 'native' else []
    elif contract['route_id'] == 'humanoid-motion':
        if contract['motion_mode'] == 'rebuild':
            needed.append('Node.js')
        import numpy, scipy
        from numpy.lib import NumpyVersion
        for module, low, high in ((numpy, '1.23.5', '3.0.0'), (scipy, '1.10.0', '2.0.0')):
            if not NumpyVersion(low) <= NumpyVersion(module.__version__) < NumpyVersion(high):
                raise ValueError('Unsupported Ajian dependency: ' + module.__name__)
    for name in needed:
        capability = capabilities.get(name, {})
        if not isinstance(capability, dict):
            raise ValueError('Capability must be an object: ' + name)
        kind = capability.get('kind')
        expected_kind = {'NumPy': 'python-package', 'SciPy': 'python-package', 'Pillow': 'python-package', 'sprite-gen': 'skill', 'image generation': 'service-evidence'}.get(name, 'executable')
        if kind != expected_kind:
            raise ValueError('Missing capability or incorrect provider kind: ' + name)
        if name in ('NumPy', 'SciPy') and capability.get('distribution') != name.lower():
            raise ValueError('Incorrect distribution for ' + name)
        if name == 'Pillow' and capability.get('distribution') != 'Pillow':
            raise ValueError('Incorrect distribution for Pillow capability')
        if kind in {'executable', 'skill'}:
            path = Path(assets.text_field(capability, 'path')).expanduser()
            path = path if path.is_absolute() else assets.relative_file(root, path.as_posix())
            if not path.is_file() or (kind == 'executable' and not os.access(path, os.X_OK)) or (kind == 'skill' and path.name != 'SKILL.md'):
                raise ValueError('Unavailable capability: ' + name)
            declared_version = assets.text_field(capability, 'version')
            if name == 'Blender >=4.5':
                match = re.search(r'(\d+)\.(\d+)', declared_version)
                if not match or tuple(map(int, match.groups())) < (4, 5):
                    raise ValueError('Declared Blender version must be >=4.5')
        elif kind == 'python-package':
            from importlib.metadata import version, PackageNotFoundError
            try:
                found = version(assets.text_field(capability, 'distribution'))
            except PackageNotFoundError as exc:
                raise ValueError('Unavailable Python capability: ' + name) from exc
            if found != capability.get('version'):
                raise ValueError('Python capability version mismatch: ' + name)
        elif kind == 'service-evidence':
            proof = json.loads(evidence(root, capability.get('evidence')).read_text(encoding='utf-8'))
            if not isinstance(proof, dict) or proof.get('capability') != name or proof.get('available') is not True:
                raise ValueError('Unavailable service capability: ' + name)
            assets.text_field(proof, 'checked_at')
            assets.text_field(proof, 'version')
        else:
            raise ValueError('Missing capability: ' + name)



def validate_motion(root, contract):
    """Bind source diagnostics or baked channel evidence. Never approve a shot."""
    source = contract['route_id'] == 'humanoid-motion'
    mode = contract.get('motion_mode')
    if source and mode not in ('gait', 'template', 'rebuild', 'walking-scene', 'import', 'native', 'external'):
        raise ValueError('Select motion_mode')
    receipt = contract.get('motion_evidence')
    if receipt is None and 'review' not in contract and 'assets_manifest' not in contract:
        return  # input preflight
    if not isinstance(receipt, dict):
        raise ValueError('Missing motion evidence')
    data = json.loads(evidence(root, receipt['manifest']).read_text())
    if not source:
        input_key = 'features'
        if data.get('schema') == 'project-bake-1':
            input_key = 'source'
            start, end = data['frames']
            peak = data['peak_matrix_delta']
            if (type(start) is not int or type(end) is not int or end-start+1 != data['samples']
                    or not isinstance(data['mapping'], dict) or set(peak) != set(data['mapping'])
                    or not peak or not all(math.isfinite(v) and v >= 0 for v in peak.values())
                    or max(peak.values()) <= 1e-7 or data['host_sha256'] == data['output_sha256']):
                raise ValueError('Invalid project bake samples')
        for key in ('host', input_key, 'output'):
            field = key + '_sha256'
            evidence(root, receipt[key])
            if data.get(field) != receipt[key]['sha256']:
                raise ValueError('Mismatched bake: ' + key)
        if data.get('targets_sha256'):
            evidence(root, receipt['targets'])
            if receipt['targets']['sha256'] != data['targets_sha256']:
                raise ValueError('Changed IK plan')
        if data.get('channel_readback') is not True or not data.get('mapping') or data.get('samples',0)<2:
            raise ValueError('Missing channel readback')
        return
    if mode in ('native', 'external'):
        path = evidence(root, receipt['source'])
        if (data.get('schema') != 'project-motion-1' or data.get('mode') != mode
                or not path.stat().st_size or data.get('source_sha256') != receipt['source']['sha256']
                or type(data.get('samples')) is not int or data['samples'] < 2):
            raise ValueError('Invalid project source')
        assets.text_field(data, 'origin')
        events = data.get('events')
        if not isinstance(events, list) or not events:
            raise ValueError('Missing source events')
        for event in events:
            assets.text_field(event, 'name')
            assets.text_field(event, 'observation')
            if type(event.get('sample')) is not int or not 0 <= event['sample'] < data['samples']:
                raise ValueError('Event outside source')
        return
    if data.get('schema') != 'ajian-motion-1':
        raise ValueError('Unknown motion manifest')
    expected = {'gait': {'walk','coordinated-run','sprint'}, 'template': {'template'},
                'walking-scene': {'walking-scene'}, 'rebuild': {'6.3'}, 'import': {'import'}}
    if data.get('controller') not in expected[mode]:
        raise ValueError('Controller does not match declared mode')
    bound = {}
    for name in ('motion.json','source-check.json','features.json'):
        path = evidence(root, receipt[name])
        if receipt[name]['sha256'] != data['files'][name]:
            raise ValueError('Mismatched motion file: '+name)
        bound[name] = json.loads(path.read_text())
    motion, check, features = (bound[k] for k in ('motion.json','source-check.json','features.json'))
    n = len(motion['poses'])
    if (n < 9 or n != data['samples'] or n != check['frames'] or n != len(features['data'])
            or features['schema'] != 'ajian-fk-1' or not isinstance(check['found'],list)
            or len(check['found']) != data['alerts'] or round(motion['duration'], 4) != check['seconds']
            or motion['duration'] != features['duration'] or motion['duration'] != data['seconds']):
        raise ValueError('Inconsistent motion samples or checks')
    for row, sample in zip(motion['poses'], features['data']):
        if (not isinstance(row, list) or len(row) != 207 or not all(math.isfinite(x) for x in row)
                or not isinstance(sample, dict) or len(sample.get('local_xyzw',[])) != 51
                or any(not abs(sum(v*v for v in row[i:i+4])-1)<.011 for i in range(3,207,4))):
            raise ValueError('Invalid motion rows')
    if 'review' in contract:
        review = json.loads(evidence(root, receipt['disposition']).read_text())
        if (review.get('check_sha256') != receipt['source-check.json']['sha256']
                or len(review['decisions']) != data['alerts']
                or any(not isinstance(t,str) or not t.strip() for t in review['decisions'])):
            raise ValueError('Account for every alert in source order')


def validate_samples(spec, result):
    """Check the reported coverage of a declared event, in source frames."""
    frames, sub = spec.get('frames'), spec.get('substeps', 1)
    if (not isinstance(frames, list) or len(frames) != 2 or
            any(type(v) is not int for v in (*frames, sub)) or
            frames[0] > frames[1] or not 1 <= sub <= 64):
        raise ValueError('Invalid character sample range')
    start, end = frames[0] * sub, frames[1] * sub
    kind, mode = spec.get('kind'), spec.get('mode')
    rows = result.get('measures')
    if kind == 'control' and mode in ('lock', 'step', 'match') and start < end:
        start = end if mode == 'match' else start + 1
    elif kind == 'contact':
        rows = result.get('evaluated_samples')
        if result.get('missing') != [] or result.get('findings') != []:
            raise ValueError('Missing or failed character contact')
    elif kind != 'layers' or mode not in ('closed', 'intersection') or mode != result.get('mode'):
        raise ValueError('Unknown or inconsistent character measurement')
    if not isinstance(rows, list) or len(rows) != end - start + 1:
        raise ValueError('Incomplete character samples')
    for i, sample in enumerate(rows, start):
        if not isinstance(sample, dict) or sample.get('frame') != i / sub:
            raise ValueError('Unexpected character sample frame')
        if kind == 'contact':
            if sample.get('contact_id') != spec['id'] or 'min_clearance_m' not in sample:
                raise ValueError('Wrong character contact or missing clearance')
        elif sample.get('failed') is not False:
            raise ValueError('Unverified character sample')
        if kind == 'layers' and (sample.get('intersections') != 0 or
                                 (mode == 'closed' and sample.get('buried') != 0)):
            raise ValueError('Character layer conflict')


def validate_character_checks(root, entries, locked, binding, required):
    """Bind technical reports to locked assets and the current presentation review."""
    if not isinstance(entries, list) or not entries:
        raise ValueError('Missing character checks')
    used = set()
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError('Invalid character checks')
        evidence(root, item.get('scene'))
        plan = json.loads(evidence(root, item.get('plan')).read_text(encoding='utf-8-sig'))
        tech = json.loads(evidence(root, item.get('report')).read_text(encoding='utf-8-sig'))
        if not isinstance(plan, dict) or not isinstance(tech, dict):
            raise ValueError('Invalid character plan or report')
        who = plan.get('character')
        if (not isinstance(who, dict) or who != tech.get('character') or
                any(who.get(k) != binding[k] for k in ('run_id', 'shot_id')) or
                assets.text_field(who, 'model_sha256') not in locked or
                tech.get('scene_sha256') != item['scene']['sha256'] or
                tech.get('plan_sha256') != item['plan']['sha256']):
            raise ValueError('Stale character evidence')
        fps = tech.get('source_fps')
        if (type(fps) not in (float, int) or not math.isfinite(fps) or fps <= 0 or
                (not math.isclose(fps, binding['fps']) and 'time_mapping' not in required)):
            raise ValueError('Invalid or unreviewed character time mapping')
        specs, results = plan.get('checks'), tech.get('checks')
        if (tech.get('status') != 'PASS' or not isinstance(specs, list) or not specs
                or not isinstance(results, dict) or len(specs) != len(results)):
            raise ValueError('Missing or failed character measurements')
        for spec in specs:
            key = assets.text_field(spec, 'id')
            result = results.get(key)
            if (key in used or key not in required or not isinstance(result, dict)
                    or result.get('status') != 'PASS'):
                raise ValueError('Unreviewed or failed character check')
            validate_samples(spec, result)
            used.add(key)


def validate_shot_evidence(root, contract, review, approval, manifest):
    """Optional v1 extension. Validate evidence identity, not artistic merit."""
    bundle_ref = review['shot_evidence']
    bundle = json.loads(evidence(root, bundle_ref).read_text(encoding='utf-8-sig'))
    if approval.get('shot_evidence_sha256') != bundle_ref['sha256']:
        raise ValueError('Approval does not bind shot evidence')
    expected = dict(schema_version=1, master_sha256=review['master_evidence']['sha256'],
                    output_sha256=review['output_evidence']['sha256'],
                    assets_sha256=contract['assets_manifest']['sha256'])
    if not isinstance(bundle, dict) or any(bundle.get(k) != v for k, v in expected.items()):
        raise ValueError('Stale shot evidence')
    run = assets.text_field(bundle, 'run_id')
    rows = bundle.get('shots')
    if not isinstance(rows, list) or len(rows) != len(review['timeline']):
        raise ValueError('Incomplete shot evidence')
    declared = review.get('character_shots', [])
    if (not isinstance(declared, list) or any(not isinstance(k, str) for k in declared)
            or len(set(declared)) != len(declared)
            or set(declared) - {t['shot_id'] for t in review['timeline']}):
        raise ValueError('Invalid character shot selection')
    locked = {a['sha256'] for a in manifest['assets']}
    for target, row in zip(review['timeline'], rows):
        if not isinstance(row, dict) or row.get('shot_id') != target['shot_id']:
            raise ValueError('Unexpected shot order')
        report = json.loads(evidence(root, row.get('report')).read_text(encoding='utf-8-sig'))
        binding = dict(target, run_id=run, output_sha256=expected['output_sha256'], fps=review['fps'])
        if not isinstance(report, dict) or any(report.get(k) != v for k, v in binding.items()):
            raise ValueError('Wrong run, output or shot in report')
        checks = report.get('checks')
        required = row.get('required')
        if (not isinstance(required, list) or not required or
                not all(isinstance(k, str) and k.strip() for k in required) or
                len(set(required)) != len(required) or not isinstance(checks, dict) or
                any(checks.get(k) != 'pass' for k in set(required) | {'visibility', 'readability'})):
            raise ValueError('Incomplete or failed shot review')
        if 'character_checks' in row or target['shot_id'] in declared:
            validate_character_checks(root, row.get('character_checks'), locked, binding, required)
        for ref in row.get('inputs', []):
            evidence(root, ref)


def validate_contract(root, contract, check_environment=False):
    root = Path(root).resolve()
    if not isinstance(contract, dict) or contract.get('schema_version') != 1:
        raise ValueError('Handoff contract requires schema_version=1')
    for key in ('repository_id', 'project_id', 'visual_profile', 'implementation_profile'):
        assets.text_field(contract, key)
    route = routes().get(contract.get('route_id'))
    if route is None or contract.get('asset_unit') != route['asset_unit']:
        raise ValueError('Unknown route or incompatible asset_unit')
    if contract['route_id'] in ('humanoid-motion','humanoid-bake'):
        validate_motion(root, contract)
    if 'hidden_region_policies' in route:
        if contract.get('hidden_region_policy') not in route['hidden_region_policies']:
            raise ValueError('Missing/invalid hidden_region_policy')

    upstream = contract.get('upstream')
    if not isinstance(upstream, list) or not upstream:
        raise ValueError('Formal handoff requires locked upstream references')
    for ref in upstream:
        if not isinstance(ref, dict):
            raise ValueError('Upstream reference must be an object')
        if ref.get('status') != 'locked':
            raise ValueError('Upstream is not locked')
        assets.text_field(ref, 'version')
        path = evidence(root, ref)
        if path.suffix == '.json':
            artifact = json.loads(path.read_text(encoding='utf-8-sig'))
            if not isinstance(artifact, dict) or artifact.get('status') != 'locked' or artifact.get('version') != ref['version']:
                raise ValueError('Upstream declarations differ from artifact')
    # Hidden overlap repair is a normal authoring method, not another approval gate.
    # Validate an explicitly supplied legacy policy receipt, but do not require one.
    if contract.get('hidden_region_policy') == 'inferred-repair' and 'policy_approval' in contract:
        policy_path = evidence(root, contract.get('policy_approval'))
        policy = json.loads(policy_path.read_text(encoding='utf-8-sig'))
        expected = {key: contract[key] for key in ('repository_id', 'project_id', 'route_id', 'hidden_region_policy')}
        expected['upstream_sha256'] = [ref['sha256'] for ref in upstream]
        if not isinstance(policy, dict) or any(policy.get(key) != value for key, value in expected.items()):
            raise ValueError('Policy approval does not bind this handoff')
        assets.validate_attribution(policy)
    if route['backend_required'] or 'review' in contract:
        backend = contract.get('backend', {})
        entry = assets.relative_file(root, assets.text_field(backend, 'entrypoint'))
        if not entry.is_file() or any(part in {'.agents', '.claude', 'skills'} for part in Path(backend['entrypoint']).parts):
            raise ValueError('Backend must be a project entrypoint, not a Skill')
        evidence(root, backend.get('validation_evidence'))
    if 'assets_manifest' in contract:
        manifest_path = evidence(root, contract['assets_manifest'])
        manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
        if not isinstance(manifest, dict) or manifest.get('repository_id') != contract['repository_id']:
            raise ValueError('Handoff asset repository mismatch')
        assets.validate_manifest(manifest, root=root, strict=True, expected_project=contract['project_id'])
        if not manifest['assets']:
            raise ValueError('Formal handoff requires nonempty assets')
        if any(asset['status'] != 'locked' for asset in manifest['assets']):
            raise ValueError('Formal backend handoff requires locked assets')
        for asset in manifest['assets']:
            path = assets.relative_file(root, asset['path'])
            if not path.is_file() or path.stat().st_size != asset['size'] or assets.file_sha(path) != asset['sha256']:
                raise ValueError('Missing/corrupt handoff asset: ' + asset['path'])
    for flag in ('require_decoded_output', 'require_audio'):
        if flag in contract and type(contract[flag]) is not bool:
            raise ValueError('Invalid review flag')
    if contract.get('require_audio') and not contract.get('require_decoded_output'):
        raise ValueError('Audio check needs decoded output')
    if contract.get('require_decoded_output') and 'review' not in contract:
        raise ValueError('Decoded output requires a review')
    if 'review' in contract:
        if 'assets_manifest' not in contract:
            raise ValueError('Gate review requires an assets_manifest')
        validate_review(contract['review'])
        review = contract['review']
        master_path = evidence(root, review.get('master_evidence'))
        master = json.loads(master_path.read_text(encoding='utf-8-sig'))
        if not isinstance(master, dict) or master.get('status') != 'locked' or master.get('timeline') != review['master_timeline'] or master.get('fps') != review['fps']:
            raise ValueError('Review declarations differ from locked master evidence')
        evidence(root, review.get('output_evidence'))
        approval_path = evidence(root, review.get('approval_evidence'))
        approval = json.loads(approval_path.read_text(encoding='utf-8-sig'))
        expected = {key: review[key] for key in ('gate', 'review_scope', 'timeline', 'fps', 'total_frames')}
        if review['gate'] == 'gate-5':
            expected['locale'] = review['locale']
        expected.update(repository_id=contract['repository_id'], project_id=contract['project_id'],
                        master_sha256=review['master_evidence']['sha256'], output_sha256=review['output_evidence']['sha256'])
        if not isinstance(approval, dict) or any(approval.get(key) != value for key, value in expected.items()):
            raise ValueError('Gate approval evidence is bound to different scope/output')
        assets.validate_attribution(approval)
        if 'shot_evidence' in review or 'shot_evidence_sha256' in approval or 'character_shots' in review:
            if 'shot_evidence' not in review:
                raise ValueError('Missing bound shot evidence')
            validate_shot_evidence(root, contract, review, approval, manifest)
        if contract.get('require_decoded_output'):
            media = load_module('output_review', SKILL / 'scripts/output_review.py')
            report = media.decode(evidence(root, review['output_evidence']), review['fps'],
                                  review['total_frames'], contract.get('require_audio', False))
            if report['status'] != 'pass':
                raise ValueError('Decoded output mismatch: ' + str(report['issues']))
    if check_environment:
        preflight(root, route, contract)
    scope = 'gate-review' if 'review' in contract else 'assets' if 'assets_manifest' in contract else 'inputs'
    return {'route': contract['route_id'], 'validation': 'pass', 'validation_scope': scope,
            'environment_checked': check_environment, 'approval_granted': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--contract', type=Path, required=True)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    try:
        contract = json.loads(args.contract.read_text(encoding='utf-8-sig'))
        print(json.dumps(validate_contract(args.project, contract, args.preflight)))
    except (ImportError, ValueError, OSError, KeyError, TypeError, ZeroDivisionError, subprocess.CalledProcessError) as exc:
        parser.exit(1, 'CONTRACT_INVALID: ' + str(exc) + '\n')


if __name__ == '__main__':
    main()
