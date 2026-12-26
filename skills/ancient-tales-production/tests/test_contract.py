import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('validate_contract', Path(__file__).resolve().parents[1] / 'scripts/validate_contract.py')
validator = importlib.util.module_from_spec(spec); spec.loader.exec_module(validator)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.contract = dict(schema_version=1, repository_id='test', project_id='p',
                             visual_profile='shadow_puppet', implementation_profile='godot',
                             route_id='flat-components', asset_unit='component-png', hidden_region_policy='concept-covered',
                             upstream=[dict(self.proof('content/definition.json', {'status': 'locked', 'version': 'v1'}), version='v1', status='locked')])

    def tearDown(self):
        self.temp.cleanup()

    def proof(self, name, data):
        path = self.root / name; path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        return {'path': name, 'sha256': validator.assets.file_sha(path)}

    def gate_contract(self, gate='gate-4', sample_indices=(0, 1, 2)):
        master = [{'shot_id': f'S{i:03}', 'frames': 24} for i in range(1, 7)]
        selected = [master[i] for i in sample_indices] if gate == 'gate-4' else master
        self.contract['backend'] = {'entrypoint': 'scripts/build.py', 'validation_evidence': self.proof('audit/backend.json', {'pass': True})}
        self.proof('scripts/build.py', {'fixture': 'not executed'})
        asset_path = 'projects/p/a.png'; asset_ref = self.proof(asset_path, 'synthetic asset')
        asset = dict(asset_id='a', project_id='p', version='v1', path=asset_path,
                     sha256=asset_ref['sha256'], size=(self.root/asset_path).stat().st_size, status='locked',
                     uri=f"hf://buckets/owner/test/test/objects/{asset_ref['sha256']}.png")
        receipt = {k: asset[k] for k in ('asset_id', 'project_id', 'version', 'sha256')}
        receipt.update(repository_id='test', approved_by='fixture', approved_at='2026-11-05')
        ref = self.proof('content/receipt.json', receipt)
        asset.update(approval_receipt=ref['path'], approval_receipt_sha256=ref['sha256'])
        self.contract['assets_manifest'] = self.proof('assets.lock.json', dict(repository_id='test', bucket='owner/test', assets=[asset]))
        review = dict(gate=gate, review_scope='sample' if gate == 'gate-4' else 'full-film',
                      master_timeline=master, timeline=selected, fps=24, total_frames=sum(s['frames'] for s in selected),
                      director_review_status='pass', director_taste_review_status='pass')
        if gate == 'gate-5':
            review['locale'] = 'zh-CN'
        review['master_evidence'] = self.proof('content/master.json', {'status': 'locked', 'timeline': master, 'fps': 24})
        review['output_evidence'] = self.proof('output/sample.bin', 'synthetic preview')
        approval = {k: review[k] for k in ('gate', 'review_scope', 'timeline', 'fps', 'total_frames')}
        if gate == 'gate-5':
            approval['locale'] = review['locale']
        approval.update(repository_id='test', project_id='p', master_sha256=review['master_evidence']['sha256'],
                        output_sha256=review['output_evidence']['sha256'], approved_by='fixture', approved_at='2026-11-05')
        review['approval_evidence'] = self.proof('content/gate-receipt.json', approval)
        self.contract['review'] = review
        return self.contract

    def with_shots(self, status='pass', run='R'):
        contract = self.gate_contract()
        review = contract['review']
        output = review['output_evidence']['sha256']
        rows = []
        for item in review['timeline']:
            checks = dict(visibility=status, readability='pass', contact='pass')
            data = dict(item, output_sha256=output, fps=24, run_id=run, checks=checks)
            rows.append(dict(shot_id=item['shot_id'], required=['contact'],
                             inputs=[contract['backend']['validation_evidence']],
                             report=self.proof(item['shot_id']+'.json', data)))
        bundle = dict(schema_version=1, run_id='R', output_sha256=output,
                      master_sha256=review['master_evidence']['sha256'],
                      assets_sha256=contract['assets_manifest']['sha256'], shots=rows)
        ref = review['shot_evidence'] = self.proof('review.json', bundle)
        path = review['approval_evidence']['path']
        approval = json.loads((self.root/path).read_text())
        approval['shot_evidence_sha256'] = ref['sha256']
        review['approval_evidence'] = self.proof(path, approval)
        return contract

    def character_shot(self, fault=None):
        contract = self.with_shots()
        review = contract['review']
        review['character_shots'] = ['S001']
        bundle = json.loads((self.root/'review.json').read_text())
        row = bundle['shots'][0]
        locked = json.loads((self.root/'assets.lock.json').read_text())['assets'][0]['sha256']
        who = dict(shot_id='S002' if fault == 'shot' else 'S001', run_id='R',
                   model_sha256='0'*64 if fault == 'model' else locked)
        spec = dict(id='contact', kind='layers', mode='closed', frames=[2, 3], substeps=2,
                    outer='Coat', inner='Body')
        plan = self.proof('plan.json', dict(character=who, checks=[spec]))
        scene = self.proof('shot.blend', 'fixture')
        measures = [dict(frame=f, intersections=0, buried=0, failed=False) for f in [2, 2.5, 3]]
        if fault == 'missing':
            measures.pop(1)
        if fault == 'buried':
            measures[0]['buried'] = 1
        check = dict(status='PASS', mode='closed', measures=measures)
        tech = dict(character=who, scene_sha256=scene['sha256'], plan_sha256=plan['sha256'],
                    source_fps=24, checks=dict(contact=check), status='PASS')
        if fault in ('scene_sha256', 'plan_sha256', 'status', 'source_fps'):
            tech[fault] = 30 if fault == 'source_fps' else 'REVISE'
        if fault == 'stale':
            tech['character'] = dict(who, run_id='old')
        if fault == 'partial':
            check['status'] = 'NOT_OBSERVED'
        if fault != 'omit':
            row['character_checks'] = [dict(plan=plan, scene=scene, report=self.proof('technical.json', tech))]
        ref = review['shot_evidence'] = self.proof('review.json', bundle)
        path = review['approval_evidence']['path']
        approval = json.loads((self.root/path).read_text())
        approval['shot_evidence_sha256'] = ref['sha256']
        review['approval_evidence'] = self.proof(path, approval)
        return contract

    def test_character_binding_and_coverage(self):
        passed = validator.validate_contract(self.root, self.character_shot())
        self.assertFalse(passed['approval_granted'])
        for fault in ('shot', 'model', 'missing', 'buried', 'scene_sha256', 'plan_sha256',
                      'status', 'source_fps', 'stale', 'partial', 'omit'):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                validator.validate_contract(self.root, self.character_shot(fault))

    def test_character_measurement_event_boundaries(self):
        spec = dict(id='arm', kind='control', mode='step', frames=[12, 13], substeps=2)
        rows = [dict(frame=f, failed=False) for f in (12.5, 13)]
        validator.validate_samples(spec, dict(measures=rows))
        spec['mode'] = 'match'
        validator.validate_samples(spec, dict(measures=rows[1:]))
        with self.assertRaises(ValueError):
            validator.validate_samples(spec, dict(measures=rows[:1]))
        spec = dict(id='grip', kind='contact', frames=[3, 4])
        points = [dict(frame=f, contact_id='grip', min_clearance_m=0) for f in (3, 4)]
        result = dict(missing=[], findings=[], evaluated_samples=points)
        validator.validate_samples(spec, result)
        points[1]['contact_id'] = 'other'
        with self.assertRaises(ValueError):
            validator.validate_samples(spec, result)

    def test_scope_and_recheck(self):
        c = self.with_shots()
        self.assertFalse(validator.validate_contract(self.root, c)['approval_granted'])
        (self.root/'S001.json').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'changed'):
            validator.validate_contract(self.root, c)
        with self.assertRaisesRegex(ValueError, 'Wrong run'):
            validator.validate_contract(self.root, self.with_shots(run='old'))
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            validator.validate_contract(self.root, self.with_shots(status='pending'))
        c = self.with_shots()
        del c['review']['shot_evidence']
        with self.assertRaisesRegex(ValueError, 'Missing bound'):
            validator.validate_contract(self.root, c)

    def test_handoff_checks_hashes_without_granting_approval(self):
        self.assertFalse(validator.validate_contract(self.root, self.contract)['approval_granted'])
        (self.root / 'content/definition.json').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'changed'): validator.validate_contract(self.root, self.contract)

    def test_hidden_repair_has_no_extra_approval_gate_and_legacy_receipt_is_checked(self):
        self.contract['hidden_region_policy'] = 'inferred-repair'
        result = validator.validate_contract(self.root, self.contract)
        self.assertFalse(result['approval_granted'])
        policy = {key: self.contract[key] for key in ('repository_id', 'project_id', 'route_id', 'hidden_region_policy')}
        policy.update(upstream_sha256=[ref['sha256'] for ref in self.contract['upstream']], approved_by='fixture', approved_at='2026-11-05')
        self.contract['policy_approval'] = self.proof('content/policy.json', policy)
        validator.validate_contract(self.root, self.contract)
        policy['upstream_sha256'] = ['wrong']
        self.contract['policy_approval'] = self.proof('content/policy.json', policy)
        with self.assertRaisesRegex(ValueError, 'does not bind'):
            validator.validate_contract(self.root, self.contract)
        del self.contract['policy_approval']
        self.contract['route_id'] = 'static-pose'
        with self.assertRaisesRegex(ValueError, 'asset_unit'): validator.validate_contract(self.root, self.contract)

    def test_locked_upstream_cannot_be_declared_over_a_draft_artifact(self):
        self.contract['upstream'][0].update(self.proof('content/definition.json', {'status': 'needs-sync', 'version': 'v1'}))
        with self.assertRaisesRegex(ValueError, 'declarations'): validator.validate_contract(self.root, self.contract)

    def test_sample_and_full_film_are_distinct_and_receipts_are_bound(self):
        contract = self.gate_contract()
        validator.validate_contract(self.root, contract)
        contract['review']['review_scope'] = 'full-film'
        with self.assertRaisesRegex(ValueError, 'scope'): validator.validate_contract(self.root, contract)
        contract = self.gate_contract('gate-5')
        validator.validate_contract(self.root, contract)
        contract['review']['timeline'] = contract['review']['timeline'][:3]
        with self.assertRaisesRegex(ValueError, 'all shots'): validator.validate_contract(self.root, contract)

    def test_sample_preserves_relative_order_even_with_matching_receipt(self):
        validator.validate_contract(self.root, self.gate_contract(sample_indices=(0, 2, 4)))
        with self.assertRaisesRegex(ValueError, 'locked master order'):
            validator.validate_contract(self.root, self.gate_contract(sample_indices=(2, 0, 4)))

    def test_gate5_receipt_cannot_be_reused_for_another_locale(self):
        contract = self.gate_contract('gate-5')
        contract['review']['locale'] = 'en-US'
        with self.assertRaisesRegex(ValueError, 'different scope/output'): validator.validate_contract(self.root, contract)

    def test_stale_receipt_does_not_approve_changed_output_or_duration(self):
        contract = self.gate_contract()
        contract['review']['output_evidence'] = self.proof('output/revised.bin', 'changed preview')
        with self.assertRaisesRegex(ValueError, 'different scope/output'): validator.validate_contract(self.root, contract)
        contract = self.gate_contract()
        contract['review']['timeline'] = copy.deepcopy(contract['review']['timeline'])
        contract['review']['timeline'][0]['frames'] = 25
        with self.assertRaisesRegex(ValueError, 'duration'): validator.validate_contract(self.root, contract)

    def test_project_motion_and_bake(self):
        c = self.contract
        source = self.proof('input.json', {'track':[1,2,3]})
        receipt = dict(source=source)
        c.update(route_id='humanoid-motion', asset_unit='editable-motion', motion_mode='external',
                 motion_evidence=receipt)
        manifest = dict(schema='project-motion-1', mode='external', origin='project',
                        source_sha256=source['sha256'], samples=3,
                        events=[dict(sample=1, name='contact', observation='left planted')])
        receipt['manifest'] = self.proof('manifest.json', manifest)
        self.assertFalse(validator.validate_contract(self.root,c)['approval_granted'])
        manifest['events'][0]['sample'] = 3
        receipt['manifest'] = self.proof('manifest.json', manifest)
        with self.assertRaises(ValueError): validator.validate_contract(self.root,c)
        c.update(route_id='humanoid-bake', asset_unit='baked-motion')
        receipt.update(host=self.proof('host.json',{}), output=self.proof('take.json',{'action':1}))
        bake = dict(schema='project-bake-1', channel_readback=True, frames=[1,3], samples=3,
                    mapping={'body':'Body'}, peak_matrix_delta={'body':.5},
                    **{k+'_sha256':receipt[k]['sha256'] for k in ('host','source','output')})
        receipt['manifest'] = self.proof('manifest.json',bake)
        self.assertFalse(validator.validate_contract(self.root,c)['approval_granted'])
        bake['peak_matrix_delta']['body'] = 0
        receipt['manifest'] = self.proof('manifest.json',bake)
        with self.assertRaises(ValueError): validator.validate_contract(self.root,c)
        self.assertEqual(validator.routes()['pose-reference']['external'], ['Blender >=4.5'])

    def test_motion_bound_receipts(self):
        c = self.contract
        c.update(route_id='humanoid-motion', asset_unit='editable-motion', motion_mode='gait')
        validator.validate_contract(self.root, c)
        samples = [[0,0,0]+[0,0,0,1]*51]*9
        receipt = {k:self.proof(k,v) for k,v in {
            'motion.json':dict(duration=77/12, poses=samples),
            'features.json':dict(schema='ajian-fk-1',duration=77/12,data=[dict(local_xyzw=[[0,0,0,1]]*51)]*9),
            'source-check.json':dict(frames=9,seconds=6.4167,found=[{'kind':'slide'}])}.items()}
        receipt['manifest'] = self.proof('manifest.json', dict(
            schema='ajian-motion-1',controller='walk',samples=9,seconds=77/12,alerts=1,
            files={k:v['sha256'] for k,v in receipt.items()}))
        c['motion_evidence'] = receipt
        self.assertFalse(validator.validate_contract(self.root,c)['approval_granted'])
        c['motion_mode'] = 'template'
        with self.assertRaises(ValueError): validator.validate_contract(self.root,c)
        c['motion_mode'] = 'gait'
        receipt['source-check.json'] = self.proof('new.json', {})
        with self.assertRaises(ValueError): validator.validate_contract(self.root,c)
        c.update(route_id='humanoid-bake',asset_unit='baked-motion')
        with self.assertRaises((ValueError,KeyError)): validator.validate_contract(self.root,c)

    def test_preflight_requires_locked_installed_skill_and_external_capability(self):
        with self.assertRaises((ValueError, OSError)): validator.validate_contract(self.root, self.contract, True)
        runtime = validator.load_module('test_runtime', validator.PIPELINE / 'runtime.py')
        folder = self.root / '.agents/skills/2d-cutout-animation'; folder.mkdir(parents=True)
        (folder / 'SKILL.md').write_text('synthetic installed Skill')
        sha = runtime.tree(folder)
        runtime.write(self.root / 'skills.lock.json', {'skills': [{'name': folder.name, 'directory': 'skills/' + folder.name, 'requires': [], 'tree_sha256': sha, 'source_state': 'committed'}]})
        runtime.write(self.root / '.agents/skills-receipts.json', {folder.name: sha})
        with self.assertRaisesRegex(ValueError, 'Missing capability'): validator.validate_contract(self.root, self.contract, True)
        from importlib.metadata import version
        self.contract['capabilities'] = {'Pillow': {'kind': 'python-package', 'distribution': 'Pillow', 'version': version('Pillow')}}
        validator.validate_contract(self.root, self.contract, True)
        (folder / 'SKILL.md').write_text('locally edited')
        with self.assertRaisesRegex(ValueError, 'modified'): validator.validate_contract(self.root, self.contract, True)

    def test_preflight_checks_floating_route_and_its_dependencies(self):
        source = self.root / 'checkout'
        skill_root = source / 'skills'
        dependency = skill_root / 'helper/SKILL.md'
        provider = skill_root / 'query-obsidian/SKILL.md'
        production = skill_root / 'ancient-tales-production/SKILL.md'
        for entry in (dependency, provider, production):
            entry.parent.mkdir(parents=True)
            entry.write_text('Skill entry', encoding='utf-8')
        self.proof('checkout/skills.json', {'schema_version': 1, 'skills': {
            'ancient-tales-production': {'directory': 'skills/ancient-tales-production'},
            'helper': {'directory': 'skills/helper'},
            'query-obsidian': {'directory': 'skills/query-obsidian', 'requires': ['helper']},
        }})
        repository = 'https://github.com/lseyesl/skills'
        self.proof('skills.lock.json', {'source_repository': repository})
        git = ['git', '-C', str(source)]
        subprocess.run([*git, 'init', '-q'], check=True)
        subprocess.run([*git, 'remote', 'add', 'origin', repository], check=True)
        link = self.root / '.agents/skills'
        link.parent.mkdir()
        try:
            link.symlink_to(skill_root, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f'Cannot create a directory symlink: {exc}')
        self.contract.update(route_id='knowledge-query', asset_unit='source-evidence')
        with (
            patch.object(validator, 'routes', return_value=validator.routes()),
            patch.object(validator, 'SKILL', production.parent.resolve()),
        ):
            result = validator.validate_contract(self.root, self.contract, True)
            self.assertTrue(result['environment_checked'])
            self.assertFalse(result['approval_granted'])
            dependency.unlink()
            with self.assertRaisesRegex(ValueError, 'route Skill: helper'):
                validator.validate_contract(self.root, self.contract, True)
            subprocess.run([*git, 'remote', 'set-url', 'origin', 'https://example.com/skills'], check=True)
            with self.assertRaisesRegex(ValueError, 'Unexpected floating Skills origin'):
                validator.validate_contract(self.root, self.contract, True)


if __name__ == '__main__':
    unittest.main()
