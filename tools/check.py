#!/usr/bin/env python3
"""Shared local/CI entrypoint. Blender stays opt-in; no HF/API calls."""
import argparse
from pathlib import Path
import os
import re
import subprocess
import uuid
import sys
from urllib.parse import unquote

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/ancient-tales-pipeline/scripts'))
import skill_dependencies as dependencies
import json
sys.path.insert(0, str(ROOT / "tools"))
from knowledge import validate_catalog


def markdown_anchors(path):
    """Local explicit IDs and the simple ATX heading slugs used by this library."""
    text = path.read_text(encoding='utf-8-sig')
    anchors = set(re.findall(r"""<a\s+id=["']([^"']+)["']""", text))
    for heading in re.findall(r'^#{1,6} +(.+)$', text, re.M):
        anchors.add(re.sub(r'[^\w -]', '', heading.strip().lower()).replace(' ', '-'))
    return anchors


def validate_library(root):
    root = Path(root).resolve()
    catalog = dependencies.validate_registry(json.loads((root / 'skills.json').read_text(encoding='utf-8')))
    route_file = root / 'skills/ancient-tales-production/references/routes.json'
    if route_file.is_file():
        dependencies.validate_routes(json.loads(route_file.read_text(encoding='utf-8')), catalog)
    actual = {p.parent.name for p in (root / 'skills').glob('*/SKILL.md')}
    if actual != set(catalog):
        raise ValueError('skills.json differs from actual Skill entries')
    index = (root / 'index.md').read_text(encoding='utf-8')
    documents = list((root / 'docs').glob('*.md')) + list((root / 'evals').glob('*.md'))
    documents += [root / p for p in ('README.md', 'index.md', 'AGENTS.md') if (root / p).is_file()]
    for name, item in catalog.items():
        if item['directory'] + '/SKILL.md' not in index:
            raise ValueError('Skill missing from index: ' + name)
        folder = root / item['directory']
        text = (folder / 'SKILL.md').read_text(encoding='utf-8-sig')
        match = re.match(r'^---\r?\n(.*?)\r?\n---(?:\r?\n|$)', text, re.S)
        metadata = yaml.safe_load(match.group(1)) if match else None
        if not isinstance(metadata, dict) or metadata.get('name') != name or not isinstance(metadata.get('description'), str) or not metadata['description'].strip():
            raise ValueError('Invalid Skill frontmatter: ' + name)
        interface = folder / 'agents/openai.yaml'
        if interface.exists() and not isinstance(yaml.safe_load(interface.read_text(encoding='utf-8')), dict):
            raise ValueError('Invalid agent metadata: ' + name)
        documents += [p for p in folder.rglob('*.md') if not any(part in {'history', 'evals', 'examples', '.tmp', '__pycache__'} for part in p.relative_to(folder).parts)]
    links = 0
    anchor_cache = {}
    for p in documents:
        text = p.read_text(encoding='utf-8-sig')
        if p.is_relative_to(root / 'skills/ancient-tales-production/references') and 'projects/中国神话视频/' in text:
            raise ValueError('Active production reference uses a retired Vault output path: ' + str(p))
        for target in re.findall(r'\]\(([^)\n]+)\)', text):
            if '://' in target or target.startswith('<'):
                if p.is_relative_to(root / 'skills/ancient-tales-production') and re.match(r'https?://github\.com/lseyesl/skills/(blob|tree)/', target):
                    raise ValueError('Use a locked relative Skill/tool link, not a remote library route: ' + str(p))
                if p.is_relative_to(root / 'skills/ancient-tales-production') and ('/legacy-vault/' in target or '/docs/archive/' in target):
                    raise ValueError('Active production reference routes into retired backend docs: ' + str(p))
                continue
            rel, _, fragment = target.partition('#')
            rel = unquote(rel)
            if '<' in rel or (not rel and not fragment):
                continue
            dest = (p.parent / rel).resolve() if rel else p
            if not dest.exists():
                raise ValueError(f'Broken relative link: {p.relative_to(root)} -> {rel}')
            if dest.is_relative_to(root) and 'history' in dest.relative_to(root).parts:
                raise ValueError('Active document routes into history: ' + str(p))
            if fragment and dest.suffix == '.md' and dest.is_relative_to(root):
                if dest not in anchor_cache:
                    anchor_cache[dest] = markdown_anchors(dest)
                if unquote(fragment) not in anchor_cache[dest]:
                    raise ValueError(f'Broken section link: {p.relative_to(root)} -> {target}')
            links += 1
    if any((root / 'skills').glob('*/knowledge.json')) and not (root / 'catalog/taxonomy.json').is_file():
        raise ValueError('Knowledge manifests require catalog/taxonomy.json')
    if (root / 'catalog/taxonomy.json').exists():
        validate_catalog(root)
        from run_evals import validate_suite
        for suite in (root / 'skills').glob('*/evals/task-suite.json'):
            validate_suite(json.loads(suite.read_text(encoding='utf-8')))
    return {'skills': len(catalog), 'documents': len(documents), 'relative_links': links}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group', choices=['lightweight', 'metadata', 'ajian', 'blender', 'dollkit', 'gnm-body', 'isolation', 'gltf'], default='lightweight')
    parser.add_argument('--blender', help='Explicit Blender executable for optional real-engine tests')
    parser.add_argument('--gnm-weights', type=Path, help='Local official Body V4.0 NPZ')
    parser.add_argument('--gnm-python', help='Python with the GNM NumPy backend')
    parser.add_argument('--validator-module', help='Explicit installed gltf-validator module for the gltf group')
    args = parser.parse_args()
    print('LIBRARY_CHECK_OK', validate_library(ROOT), flush=True)
    if args.group == 'metadata':
        return
    temp = ROOT / '.tmp/tests'
    temp.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONDONTWRITEBYTECODE': '1', 'SKILLS_TEST_TMP': str(temp), 'TMPDIR': str(temp), 'TMP': str(temp), 'TEMP': str(temp)}
    if args.group == 'ajian':
        if not args.blender:
            parser.error('--group ajian requires --blender')
        subprocess.run([sys.executable, str(ROOT/'skills/continuous-action/tests/run_ajian.py'),
                        args.blender], cwd=ROOT, env=env, check=True)
        return
    if args.group == 'dollkit':
        if not args.blender:
            parser.error('--group dollkit requires --blender with NumPy and SciPy')
        tests = ROOT / 'skills/blender-python-modeling/tests'
        for test in ('blender_dollkit', 'blender_shot_checks', 'blender_gnm_wardrobe',
                     'blender_gnm_drape', 'blender_gnm_triposg'):
            subprocess.run([args.blender, '-b', '--factory-startup', '--disable-autoexec',
                            '--python-exit-code', '2', '-P', str(tests / (test + '.py'))],
                           cwd=ROOT, env=env, check=True)
        return
    if args.group == 'gnm-body':
        if not args.blender or not args.gnm_weights:
            parser.error('--group gnm-body requires --blender and --gnm-weights')
        run = ROOT / 'evals/runs' / ('gnm-body-' + uuid.uuid4().hex)
        print('GNM_BODY_RUN', run, flush=True)
        subprocess.run([args.gnm_python or sys.executable,
                        str(ROOT / 'skills/blender-python-modeling/tests/blender_gnm_body.py'),
                        args.blender, str(args.gnm_weights.resolve()), str(run)], check=True, env=env)
        return
    if args.group == 'isolation':
        subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'tests/test_agent_isolation.py')], cwd=ROOT, env=env, check=True)
        return
    if args.group == 'gltf':
        if not args.blender or not args.validator_module:
            parser.error('--group gltf requires --blender and --validator-module; dependencies are never installed automatically')
        subprocess.run([args.blender, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(ROOT / 'skills/blender-python-modeling/tests/blender_production_checks.py'), '--', str(temp / 'blender-production')], cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'skills/blender-python-modeling/tests/test_gltf_validation.py'), '--validator-module', args.validator_module, '--asset', str(temp / 'blender-production/production-sample.glb')], cwd=ROOT, env=env, check=True)
        return
    if args.group == 'blender':
        if not args.blender:
            parser.error('--group blender requires --blender; Blender is never installed automatically')
        for test in ('blender-python-modeling/tests/blender_shot_checks.py',
                     'blender-python-modeling/tests/blender_gnm_triposg.py',
                     'continuous-action/tests/blender_gait.py',
                     'continuous-action/tests/blender_layers.py',
                     'continuous-action/tests/blender_fit.py',
                     'continuous-action/tests/blender_screen.py',
                     'continuous-action/tests/blender_pose_reference.py',
                     'continuous-action/tests/blender_transfer.py'):
            subprocess.run([args.blender, '-b', '--factory-startup', '--disable-autoexec',
                            '--python-exit-code', '2', '-P', str(ROOT / 'skills' / test)],
                           cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, str(ROOT / 'skills/blender-python-modeling/tests/blender_model_trials.py'),
                        str(Path(args.blender).resolve()) if Path(args.blender).is_file() else args.blender,
                        str(ROOT / 'evals/runs' / ('model-trials-' + uuid.uuid4().hex))],
                       cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'skills/2d-cutout-animation/tests/blender_smoke.py'), '--blender', args.blender], cwd=ROOT, env=env, check=True)
        subprocess.run([args.blender, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(ROOT / 'skills/blender-python-modeling/tests/blender_character_asset_output.py')], cwd=ROOT, env=env, check=True)
        subprocess.run([args.blender, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(ROOT / 'skills/blender-python-modeling/tests/blender_domain_checks.py'), '--', str(temp / 'blender-domain')], cwd=ROOT, env=env, check=True)
        subprocess.run([args.blender, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(ROOT / 'skills/blender-python-modeling/tests/blender_repair_acceptance.py'), '--', str(temp / 'blender-repair')], cwd=ROOT, env=env, check=True)
        subprocess.run([args.blender, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(ROOT / 'skills/blender-python-modeling/tests/blender_production_checks.py'), '--', str(temp / 'blender-production')], cwd=ROOT, env=env, check=True)
        subprocess.run([args.blender, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(ROOT / 'skills/blender-python-modeling/tests/blender_blockout_pipeline.py'), '--', str(temp / 'blender-blockout')], cwd=ROOT, env=env, check=True)
        subprocess.run([args.blender, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(ROOT / 'skills/blender-python-modeling/tests/blender_reference_workspace.py')], cwd=ROOT, env=env, check=True)
        subprocess.run([args.blender, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(ROOT / 'skills/blender-python-modeling/tests/blender_geometry_quality.py'), '--', str(temp / 'blender-geometry-quality')], cwd=ROOT, env=env, check=True)
        subprocess.run([args.blender, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(ROOT / 'skills/blender-python-modeling/tests/blender_asset_delivery.py'), '--', str(temp / 'blender-delivery')], cwd=ROOT, env=env, check=True)
        return
    suites = [
        'skills/film-directing/tests/test_edit_timeline.py',
        'skills/film-directing/tests/test_previs.py',
        'skills/film-directing/tests/test_directing_cards.py',
        'skills/ancient-tales-production/tests/test_output_review.py',
        'skills/blender-python-modeling/tests/test_contact_track.py',
        'skills/blender-python-modeling/tests/test_dollkit.py',
        'skills/continuous-action/tests/test_gait.py',
        'skills/level-design/tests/test_offline.py',
        'skills/level-design/tests/test_routes.py',
        'tests/test_knowledge_evals.py',
        'tests/test_reconstruction_acceptance.py',
        'tests/test_p0_pipeline.py',
        'tests/test_knowledge_evidence.py',
        'skills/blender-python-modeling/tests/test_production_checks.py',
        'skills/blender-python-modeling/tests/test_blockout_gate.py',
        'skills/blender-python-modeling/tests/test_gnm_body.py',
        'skills/blender-python-modeling/tests/test_multiscale_differences.py',
        'skills/blender-python-modeling/tests/test_reference_preparation.py',
        'skills/ancient-tales-pipeline/tests/test_runtime.py',
        'tests/test_library_checks.py',
        'tests/test_motion_routing.py',
        'tests/test_shot_handoff.py',
        'skills/ancient-tales-production/tests/test_contract.py',
        'skills/continuous-action/tests/test_runtime_paths.py',
        'skills/epub-xhtml-to-markdown/tests/test_converter.py',
        'skills/2d-cutout-animation/tests/test_puppet.py',
        'skills/2d-cutout-animation/tests/test_toolbox.py',
        'skills/2d-cutout-animation/tests/test_media_stream.py',
        'skills/shadow-puppet-image/tests/test_stage_preview.py',
        'skills/shadow-puppet-image/tests/test_trace_reference.py',
        'skills/2d-cutout-animation/tests/test_export_svg_parts.py',
        'skills/2d-cutout-animation/tests/test_compile_character.py',
        'skills/2d-cutout-animation/tests/test_assembly_diagnostics.py',
        'skills/2d-cutout-animation/tests/test_layer_diagnostics.py',
        'skills/shadow-puppet-animation/tests/test_contacts.py',
        'skills/shadow-puppet-animation/tests/test_rehearse_shot.py',
        'skills/shadow-puppet-animation/tests/test_compare_art.py',
        'skills/shadow-puppet-animation/tests/test_planar_ik.py',
        'skills/blender-python-modeling/tests/test_reference_review.py',
        'skills/blender-python-modeling/scripts/test_module_ledger.py',
    ]
    for suite in suites:
        print('RUN', suite, flush=True)
        subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / suite)], cwd=ROOT, env=env, check=True)
    print('LIGHTWEIGHT_CHECKS_OK', len(suites), 'suites', flush=True)


if __name__ == '__main__':
    main()
