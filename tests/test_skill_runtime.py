"""Offline regression tests; real temporary Git repositories exercise locking."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import skill_runtime as r
import skill_dependencies as dep


class SkillRuntimeTests(unittest.TestCase):
    def setUp(self):
        parent = Path(os.environ.get('SKILLS_TEST_TMP', Path(__file__).resolve().parents[1] / '.tmp/tests'))
        parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=parent)
        self.root = Path(self.temp.name).resolve()
        (self.root / '.tmp').mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def args(self, action, **kw):
        return argparse.Namespace(project=str(self.root), action=action, source=None, **kw)

    def git(self, root, *args):
        return subprocess.check_output(['git', '-C', str(root), *args], encoding='utf-8').strip()

    def commit(self, source):
        self.git(source, 'add', '--', 'skills', 'skills.json')
        self.git(source, '-c', 'user.name=Skill Tests', '-c', 'user.email=tests@example.invalid', 'commit', '--quiet', '-m', 'fixture')
        return self.git(source, 'rev-parse', 'HEAD')

    def setup_skills(self, requires=None):
        source = self.root / 'source-skills'
        source.mkdir()
        self.git(source, 'init', '--quiet')
        self.git(source, 'config', 'core.autocrlf', 'false')
        catalog = {
            'base': {'directory': 'skills/base', 'requires': [], 'optional': []},
            'example': {'directory': 'skills/example', 'requires': requires or [], 'optional': ['base']},
        }
        for name in catalog:
            p = source / 'skills' / name / 'SKILL.md'
            p.parent.mkdir(parents=True)
            p.write_bytes(f'---\nname: {name}\ndescription: fixture\n---\nOriginal\n'.encode())
        r.write(source / 'skills.json', {'schema_version': 1, 'skills': catalog})
        self.commit(source)
        args = self.args('update', skill=['example'], allow_working_tree=False, install_dir=None)
        args.source = str(source)
        r.skills(args)
        return source, args

    def install(self, args):
        args.action = 'install'
        r.skills(args)
        return self.root / '.agents/skills/example/SKILL.md'

    def test_path_escape(self):
        with self.assertRaises(ValueError):
            r.safe(self.root, '../outside')

    def test_runpy_project_wrapper_resolves_sibling_module(self):
        entry = Path(r.__file__).resolve()
        script = 'import runpy,sys;sys.argv=[sys.argv[1],"--help"];runpy.run_path(sys.argv[0],run_name="__main__")'
        proc = subprocess.run([sys.executable, '-c', script, str(entry)], cwd=self.root, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('skills', proc.stdout)

    def test_retired_root_keeps_previous_lock_and_pinned_install(self):
        source, args = self.setup_skills()
        lock = self.root / 'skills.lock.json'
        original = lock.read_bytes()
        registry = r.read(source / 'skills.json')
        del registry['skills']['example']
        r.write(source / 'skills.json', registry)
        (source / 'skills/example/SKILL.md').unlink()
        self.commit(source)
        args.skill = None
        with self.assertRaisesRegex(ValueError, 'Unknown required Skill: example'):
            r.skills(args)
        self.assertEqual(lock.read_bytes(), original)
        self.assertIn('Original', self.install(args).read_text())
        r.skills(self.args('check'))

    def test_required_dependencies_are_automatically_locked_and_installed(self):
        source, args = self.setup_skills(['base'])
        lock = r.read(self.root / 'skills.lock.json')
        self.assertEqual([s['name'] for s in lock['skills']], ['base', 'example'])
        self.install(args)
        self.assertTrue((self.root / '.agents/skills/base/SKILL.md').exists())

    def test_optional_dependencies_are_not_automatically_installed(self):
        source, args = self.setup_skills()
        self.install(args)
        self.assertFalse((self.root / '.agents/skills/base').exists())

    def test_missing_required_dependency_and_cycles_are_rejected(self):
        for catalog in [{'x': {'requires': ['missing']}}, {'x': {'requires': ['y']}, 'y': {'requires': ['x']}}]:
            with self.assertRaises(ValueError): dep.resolve(['x'], catalog)

    def test_tampered_lock_omitting_dependency_is_rejected(self):
        source, args = self.setup_skills(['base'])
        lock = r.read(self.root / 'skills.lock.json'); lock['skills'] = [lock['skills'][-1]]
        r.write(self.root / 'skills.lock.json', lock)
        with self.assertRaisesRegex(ValueError, 'Unknown required'): self.install(args)

    def test_clean_lf_and_crlf_checkouts_produce_identical_locks_and_installation(self):
        source, args = self.setup_skills()
        locked = r.read(self.root / 'skills.lock.json')
        clone = self.root / 'crlf-source'
        subprocess.run(['git', 'clone', '--config', 'core.autocrlf=true', '--quiet', '--local', str(source), str(clone)], check=True, capture_output=True)
        self.assertFalse(self.git(clone, 'status', '--porcelain'))
        self.assertIn(b'\r\n', (clone / 'skills/example/SKILL.md').read_bytes())
        args.source = str(clone); r.skills(args)
        self.assertEqual(r.read(self.root / 'skills.lock.json'), locked)
        dest = self.install(args)
        self.assertNotIn(b'\r\n', dest.read_bytes())

    def test_old_pinned_commit_installs_without_changing_source_head(self):
        source, args = self.setup_skills()
        expected = (source / 'skills/example/SKILL.md').read_bytes()
        (source / 'skills/example/SKILL.md').write_bytes(b'new version\n')
        head = self.commit(source)
        self.assertEqual(self.install(args).read_bytes(), expected)
        self.assertEqual(self.git(source, 'rev-parse', 'HEAD'), head)

    def test_committed_install_ignores_mutable_source_files(self):
        source, args = self.setup_skills()
        expected = (source / 'skills/example/SKILL.md').read_bytes()
        (source / 'skills/example/SKILL.md').write_bytes(b'work in progress\n')
        self.assertEqual(self.install(args).read_bytes(), expected)

    def test_non_ascii_paths_and_binary_skill_assets_are_preserved(self):
        source, args = self.setup_skills()
        binary = source / 'skills/example/assets/action.blend'
        binary.parent.mkdir(); binary.write_bytes(b'\x00BLENDER\r\n\xff\x00')
        note = source / 'skills/example/参考.md'
        note.write_bytes('中文参考\n'.encode('utf-8'))
        self.commit(source); r.skills(args)
        with patch.object(subprocess, 'Popen', wraps=subprocess.Popen) as launch:
            self.install(args)
        self.assertTrue(launch.called)
        for call in launch.call_args_list:
            self.assertEqual(call.args[0][0], 'git')
        installed = self.root / '.agents/skills/example'
        self.assertEqual((installed / 'assets/action.blend').read_bytes(), binary.read_bytes())
        self.assertEqual((installed / '参考.md').read_bytes(), note.read_bytes())

    def test_dirty_update_requires_explicit_opt_in(self):
        source, args = self.setup_skills()
        before = (self.root / 'skills.lock.json').read_bytes()
        (source / 'skills/example/SKILL.md').write_bytes(b'development\n')
        with self.assertRaisesRegex(ValueError, 'allow-working-tree'): r.skills(args)
        self.assertEqual((self.root / 'skills.lock.json').read_bytes(), before)
        args.allow_working_tree = True; r.skills(args)
        self.assertEqual(r.read(self.root / 'skills.lock.json')['skills'][0]['source_state'], 'working-tree')

    def test_staged_tampering_does_not_replace_existing_install(self):
        source, args = self.setup_skills()
        dest = self.install(args); before = dest.read_bytes()
        receipt = (self.root / '.agents/skills-receipts.json').read_bytes()
        original = r.stage_skill
        def tamper(*a):
            original(*a); (a[2] / 'SKILL.md').write_bytes(b'changed after validation\n')
        with patch.object(r, 'stage_skill', side_effect=tamper):
            with self.assertRaisesRegex(ValueError, 'Staged Skill differs'): r.skills(args)
        self.assertEqual(dest.read_bytes(), before)
        self.assertEqual((self.root / '.agents/skills-receipts.json').read_bytes(), receipt)

    def test_development_source_race_does_not_install(self):
        source, args = self.setup_skills()
        (source / 'skills/example/SKILL.md').write_bytes(b'development\n')
        args.allow_working_tree = True; r.skills(args); args.action = 'install'
        original = r.shutil.copytree
        def mutate(src, dest, **kw):
            (Path(src) / 'SKILL.md').write_bytes(b'changed during copying\n')
            return original(src, dest, **kw)
        with patch.object(r.shutil, 'copytree', side_effect=mutate):
            with self.assertRaisesRegex(ValueError, 'Staged Skill differs'): r.skills(args)
        self.assertFalse((self.root / '.agents/skills/example').exists())

    def test_reduced_lock_reconciles_only_unmodified_managed_skills(self):
        source, args = self.setup_skills(['base'])
        old = self.install(args)
        original = old.read_bytes()
        unmanaged = old.parents[1] / 'private'
        unmanaged.mkdir()
        args.skill = ['base']
        args.action = 'update'
        r.skills(args)
        args.action = 'check'
        with self.assertRaisesRegex(ValueError, 'Obsolete'):
            r.skills(args)
        args.action = 'install'
        old.write_bytes(b'user changes')
        with self.assertRaisesRegex(ValueError, 'Locally modified'):
            r.skills(args)
        self.assertEqual(old.read_bytes(), b'user changes')
        old.write_bytes(original)
        private = old.parent / '.tmp'
        private.mkdir()
        with self.assertRaisesRegex(ValueError, 'Unmanaged content'):
            r.skills(args)
        self.assertTrue(private.is_dir())
        private.rmdir()
        with patch.object(r, 'write', side_effect=OSError('receipt failure')):
            with self.assertRaises(OSError):
                r.skills(args)
        self.assertEqual(old.read_bytes(), original)
        r.skills(args)
        args.action = 'check'
        r.skills(args)
        self.assertFalse(old.parent.exists())
        self.assertTrue(unmanaged.is_dir())
        self.assertEqual(set(r.read(self.root / '.agents/skills-receipts.json')), {'base'})

    def test_skill_local_edit_is_preserved(self):
        source, args = self.setup_skills(); dest = self.install(args)
        dest.write_bytes(b'user edit')
        with self.assertRaisesRegex(ValueError, 'Locally modified'): r.skills(args)
        self.assertEqual(dest.read_bytes(), b'user edit')

    def test_skill_repeated_install_and_source_free_check(self):
        source, args = self.setup_skills()
        self.install(args); self.install(args)
        args.action = 'check'; args.source = None
        with patch.object(r, 'git_bytes', side_effect=AssertionError('check must be offline')):
            r.skills(args)

    def test_failed_stage_keeps_previous_install(self):
        source, args = self.setup_skills(); dest = self.install(args); before = dest.read_bytes()
        with patch.object(r, 'stage_skill', side_effect=OSError('disk full')):
            with self.assertRaises(OSError): r.skills(args)
        self.assertEqual(dest.read_bytes(), before)

    def test_activation_failure_rolls_back_every_replaced_skill(self):
        source, args = self.setup_skills(['base']); dest = self.install(args)
        receipt = (self.root / '.agents/skills-receipts.json').read_bytes(); before = dest.read_bytes()
        original = r.os.replace
        def fail(src, dst):
            if Path(src).parent.name == 'incoming' and Path(src).name == 'example':
                raise OSError('activation failed')
            return original(src, dst)
        with patch.object(r.os, 'replace', side_effect=fail):
            with self.assertRaises(OSError): r.skills(args)
        self.assertEqual(dest.read_bytes(), before)
        self.assertEqual((self.root / '.agents/skills-receipts.json').read_bytes(), receipt)

    def test_legacy_lock_still_installs_exact_worktree_bytes(self):
        source, args = self.setup_skills()
        lock = r.read(self.root / 'skills.lock.json')
        r.write(self.root / 'skills.lock.json', {'skills': [{k: v for k, v in lock['skills'][0].items() if k not in {'content_format', 'requires'}}]})
        dest = self.install(args)
        self.assertEqual(dest.read_bytes(), (source / 'skills/example/SKILL.md').read_bytes())

    def test_claude_project_target_uses_separate_receipt(self):
        source, args = self.setup_skills(); args.install_dir = '.claude/skills'; r.skills(args)
        args.action = 'install'; r.skills(args)
        self.assertTrue((self.root / '.claude/skills/example/SKILL.md').exists())
        self.assertTrue((self.root / '.claude/skills-receipts.json').exists())


if __name__ == '__main__':
    unittest.main()
