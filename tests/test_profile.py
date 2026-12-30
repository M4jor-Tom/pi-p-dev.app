import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from profile import reconcile, sm


class ProfileTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {'HOME': tmp, 'PATH': os.environ['PATH']}, clear=True))
        self.home = Path(tmp)
        self.manager = self.home / '.skills-manager'
        self.target = self.home / '.agents-power-dev/skills'
        self.link = self.target / 'probe'
        self.m = self.manifest('probe')
        self.src = Path(self.m['sources']['probe'])
        self.empty = dict(self.m, sources={}, origins={})

    def manifest(self, name):
        src = self.home / 'src' / name
        src.mkdir(parents=True)
        (src / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: test\n---\nfixture\n')
        (src / 'scripts').mkdir()
        (src / 'scripts/tool').write_text('data')
        return dict(profile='power-dev', sources={name: str(src)},
                    origins={name: {'local': f'skills/{name}'}}, files={}, settings={})

    def test_deploy_repeat_and_remove(self):
        reconcile(self.m)
        self.assertTrue(self.link.is_symlink())
        before = self.link.lstat().st_ino
        with patch('profile.sm', wraps=sm) as calls:
            reconcile(self.m)
        self.assertEqual(self.link.lstat().st_ino, before)
        self.assertTrue(all(c.args[1] in ('status', 'list') for c in calls.call_args_list))
        reconcile(self.empty)
        self.assertFalse(self.link.is_symlink())
        self.assertTrue((self.manager / 'skills/probe/SKILL.md').exists())

    def test_wrong_target(self):
        sm('agents', 'add-custom', 'pi-power-dev', '--path', str(self.home / 'other'))
        with self.assertRaisesRegex(RuntimeError, 'pi-power-dev'):
            reconcile(self.m)
        self.assertFalse(self.target.exists())
        self.assertEqual(sm('skills', 'list'), [])

    def test_alias_and_disabled_target(self):
        reconcile(self.m)
        sm('agents', 'disable', 'pi-power-dev')
        with self.assertRaisesRegex(RuntimeError, 'pi-power-dev'):
            reconcile(self.empty)
        sm('agents', 'enable', 'pi-power-dev')
        alias = self.home / 'alias'
        alias.symlink_to(self.target)
        sm('agents', 'add-custom', 'alias', '--path', str(alias))
        with self.assertRaisesRegex(RuntimeError, 'alias|pi-power-dev'):
            reconcile(self.empty)
        self.assertTrue(self.link.is_symlink())

    def test_refuse_symlinked_roots_and_legacy_checkout(self):
        self.target.parent.mkdir()
        outside = self.home / 'outside'
        outside.mkdir()
        for path in (self.manager, self.target, self.target.parent / '.git'):
            path.symlink_to(outside)
            with self.assertRaisesRegex(RuntimeError, str(path)):
                reconcile(self.m)
            path.unlink()
        self.assertEqual(list(outside.iterdir()), [])

    def assert_refused_before_cli(self, path):
        for profile in (None, 'power-dev'):
            with self.subTest(profile=profile, path=path), patch('profile.sm') as cli:
                with self.assertRaisesRegex(RuntimeError, str(path)):
                    reconcile(dict(self.m, profile=profile))
                cli.assert_not_called()

    def test_manager_lock_links_refused_before_cli(self):
        (self.manager / 'skills').mkdir(parents=True)
        lock = self.manager / '.skills-manager.lock'
        sentinel = self.home / 'private'
        sentinel.write_text('mine')
        for link in (lock.symlink_to, lock.hardlink_to):
            with self.subTest(link=link.__name__):
                link(sentinel)
                self.assert_refused_before_cli(lock)
                self.assertEqual(sentinel.read_text(), 'mine')
                self.assertTrue(lock.samefile(sentinel))
                lock.unlink()

    def test_metadata_symlinks_refused_before_cli(self):
        metadata = self.manager / 'skills/.skills-manager'
        metadata.mkdir(parents=True)
        outside = self.home / 'outside'
        sentinel = outside / 'unrelated/private'
        sentinel.parent.mkdir(parents=True)
        sentinel.write_text('mine')
        for name in ('scenario-skills', 'scenario-skills/nested/link', 'skills/record.json'):
            link = metadata / name
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(outside if name != 'skills/record.json' else sentinel)
            self.assert_refused_before_cli(link)
            self.assertEqual(sentinel.read_text(), 'mine')
            link.unlink()

    def test_legacy_migration_refused_before_cli(self):
        legacy = self.home / '.agent-skills'
        legacy.mkdir()
        sentinel = legacy / 'private'
        sentinel.write_text('mine')
        self.assert_refused_before_cli(legacy)
        self.assertEqual(sentinel.read_text(), 'mine')
        self.assertFalse((self.manager / 'skills').exists())

    def test_relocated_library_refused_before_cli(self):
        config = self.home / ('Library/Application Support' if sys.platform == 'darwin' else '.config')
        path = config / 'skills-manager/repo-config.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'repo_path': str(self.home / 'elsewhere')}))
        self.assert_refused_before_cli(path)
        self.assertFalse((self.home / 'elsewhere').exists())

    def test_unmanaged_link_and_existing_install(self):
        self.target.mkdir(parents=True)
        self.link.symlink_to(self.src)
        with self.assertRaisesRegex(RuntimeError, 'probe'):
            reconcile(self.m)
        self.assertEqual(self.link.readlink(), self.src)
        self.link.unlink()
        sm('skills', 'install', '--local', str(self.src), '--name', 'probe')
        with self.assertRaisesRegex(RuntimeError, 'probe.*provenance'):
            reconcile(self.m)
        self.assertFalse(self.link.exists())

    def test_untracked_extra_link_and_sentinel(self):
        reconcile(self.m)
        manual = self.target / 'manual'
        sentinel = self.target / 'notes.txt'
        sentinel.write_text('unrelated')
        manual.symlink_to(self.src)
        with self.assertRaisesRegex(RuntimeError, 'manual'):
            reconcile(self.empty)
        self.assertTrue(self.link.is_symlink())
        self.assertEqual(manual.readlink(), self.src)
        manual.unlink()
        reconcile(self.empty)
        self.assertEqual(sentinel.read_text(), 'unrelated')

    def test_unmanaged_discovery_conflicts(self):
        reconcile(self.m)
        for name in ('SKILL.md', 'manual.md', 'group/manual/SKILL.md', '.gitignore'):
            with self.subTest(name=name):
                path = self.target / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('probe')
                with patch('profile.sm', wraps=sm) as cli, self.assertRaisesRegex(RuntimeError, str(path)):
                    reconcile(self.empty)
                cli.assert_not_called()
                self.assertTrue(self.link.is_symlink())
                self.assertEqual(path.read_text(), 'probe')
                path.unlink()
        (self.target / 'group/notes.md').write_text('unrelated')
        reconcile(self.empty)
        self.assertFalse(self.link.is_symlink())

    def test_global_skills_refused_before_cli(self):
        skills = self.home / '.agents/skills'
        body = '---\nname: using-superpowers\ndescription: test\n---\nfixture\n'
        for name in ('using-superpowers/SKILL.md', 'group/another.md', 'SKILL.md'):
            path = skills / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
            for profile in ('p-dev', 'pame-dev'):
                with self.subTest(name=name, profile=profile), patch('profile.sm') as cli:
                    with self.assertRaisesRegex(RuntimeError, str(path)):
                        reconcile(dict(self.m, profile=profile))
                    cli.assert_not_called()
                    self.assertFalse((self.home / f'.agents-{profile}').exists())
                    self.assertEqual(path.read_text(), body)
            path.unlink()

    def test_extra_manual_deployment(self):
        reconcile(self.m)
        manual = self.manifest('manual')
        reconcile(dict(manual, profile=None))
        sm('skills', 'deploy', 'manual', '--agent', 'pi-power-dev')
        with self.assertRaisesRegex(RuntimeError, 'manual'):
            reconcile(self.empty)
        self.assertTrue((self.target / 'manual').is_symlink())
        self.assertTrue(self.link.is_symlink())

    def test_replaced_link_not_removed(self):
        reconcile(self.m)
        self.link.unlink()
        self.link.symlink_to(self.src)
        with self.assertRaisesRegex(RuntimeError, 'probe'):
            reconcile(self.empty)
        self.assertEqual(self.link.readlink(), self.src)

    def test_source_links_metadata_and_untracked_library_path(self):
        for path in (self.src / '.git', self.src / 'scripts/link'):
            if path.name == '.git':
                path.write_text('metadata')
            else:
                path.symlink_to(self.home)
            with self.assertRaisesRegex(RuntimeError, 'probe'):
                reconcile(self.m)
            path.unlink()
        central = self.manager / 'skills/probe'
        central.mkdir(parents=True, exist_ok=True)
        (central / 'manual').write_text('mine')
        with self.assertRaisesRegex(RuntimeError, 'probe'):
            reconcile(self.m)
        self.assertEqual((central / 'manual').read_text(), 'mine')
        self.assertFalse((central.parent / 'probe-2').exists())

    def test_origin_and_whole_tree_conflicts(self):
        reconcile(self.m)
        other = dict(self.m, profile='game-dev')
        reconcile(other)
        with self.assertRaisesRegex(RuntimeError, 'probe.*different') as conflict:
            reconcile(dict(self.m, origins={'probe': {'local': 'different'}}))
        for profile in ('pi-power-dev', 'pi-game-dev'):
            self.assertIn(profile, str(conflict.exception))
        tool = self.link / 'scripts/tool'
        for change in (lambda: tool.chmod(0o755), lambda: tool.write_text('edit'),
                       lambda: (self.link / 'extra').touch()):
            change()
            with self.assertRaisesRegex(RuntimeError, 'probe.*pi-power-dev'):
                reconcile(self.m)
            shutil.copy2(self.src / 'scripts/tool', tool)
        (self.link / 'extra').unlink()
        reconcile(self.empty)
        self.assertTrue((self.home / '.agents-game-dev/skills/probe').is_symlink())
        self.assertEqual(sm('skills', 'list')[0]['deployed_to'], ['pi-game-dev'])

    def test_missing_install_with_managed_and_pending_consumers(self):
        reconcile(self.m)

        def interrupt(*args):
            result = sm(*args)
            if args[1] == 'deploy' and '--dry-run' not in args:
                raise RuntimeError('interrupted')
            return result

        with patch('profile.sm', interrupt), self.assertRaisesRegex(RuntimeError, 'interrupted'):
            reconcile(dict(self.m, profile='game-dev'))
        state = self.manager / 'pi-profiles.json'
        before = state.read_bytes()
        central = self.manager / 'skills/probe'
        central.rename(self.home / 'moved')
        (self.src / 'scripts/tool').write_text('replacement')
        for profile in (None, 'p-dev'):
            with self.subTest(profile=profile):
                changed = dict(self.m, profile=profile, origins={'probe': {'local': 'different'}})
                with self.assertRaisesRegex(RuntimeError, 'probe.*different') as conflict:
                    reconcile(changed)
                for key in ('pi-power-dev', 'pi-game-dev'):
                    self.assertIn(key, str(conflict.exception))
                self.assertEqual(state.read_bytes(), before)
                self.assertFalse(central.exists())
                self.assertEqual(self.link.readlink(), central)
                self.assertFalse((self.home / '.agents-p-dev').exists())

    def test_install_then_failure_and_retry(self):
        reconcile(self.m)
        new = self.manifest('next')
        calls = []

        def fail(*args):
            if args[1] in ('deploy', 'undeploy'):
                calls.append((args[1], '--dry-run' in args))
                if '--dry-run' not in args:
                    raise RuntimeError('interrupted')
            return sm(*args)

        with patch('profile.sm', fail), self.assertRaisesRegex(RuntimeError, 'interrupted'):
            reconcile(new)
        self.assertEqual(calls, [('deploy', True), ('undeploy', True), ('deploy', False)])
        self.assertTrue(self.link.is_symlink())
        self.assertEqual(len(sm('skills', 'list')), 2)
        reconcile(new)
        self.assertFalse(self.link.exists())
        self.assertTrue((self.target / 'next').is_symlink())
        self.assertEqual(len(sm('skills', 'list')), 2)

    def test_interrupted_import_and_changed_store_path(self):
        manifest = dict(self.m, profile=None)

        def interrupt(*args):
            result = sm(*args)
            if args[1] == 'install':
                raise RuntimeError('interrupted')
            return result

        with patch('profile.sm', interrupt), self.assertRaisesRegex(RuntimeError, 'interrupted'):
            reconcile(manifest)
        reconcile(manifest)
        self.assertFalse(self.target.parent.exists())
        self.assertEqual(sm('skills', 'list')[0]['deployed_to'], [])
        state = json.loads((self.manager / 'pi-profiles.json').read_text())
        self.assertEqual(state['installs']['probe']['id'], sm('skills', 'list')[0]['id'])
        other = self.home / 'later/probe'
        self.src.rename(self.home / 'other')
        shutil.copytree(self.home / 'other', other)
        reconcile(dict(self.m, sources={'probe': str(other)}))
        self.assertTrue(self.link.is_symlink())
        self.assertEqual(len(sm('skills', 'list')), 1)

    def test_tampered_state_and_unrelated_paths(self):
        reconcile(self.m)
        sentinel = self.target.parent / 'auth.json'
        sentinel.write_text('private')
        path = self.manager / 'pi-profiles.json'
        state = json.loads(path.read_text())
        state['managed']['pi-power-dev']['../auth.json'] = 'probe'
        path.write_text(json.dumps(state))
        with self.assertRaisesRegex(RuntimeError, 'auth.json'):
            reconcile(self.empty)
        self.assertEqual(sentinel.read_text(), 'private')
        self.assertTrue(self.link.is_symlink())

    def test_no_obsolete_removal_after_preserved_or_copy(self):
        reconcile(self.m)
        new = self.manifest('next')
        link = self.target / 'next'

        def copy(*args):
            result = sm(*args)
            if args[1] == 'deploy' and '--dry-run' not in args:
                link.unlink()
                shutil.copytree(self.manager / 'skills/next', link)
            return result

        def preserved(*args):
            result = sm(*args)
            if args[1] == 'undeploy' and '--dry-run' in args:
                result['preserved'] = [str(self.link)]
            return result

        for cli, error in ((preserved, 'preserved'), (copy, 'next')):
            with patch('profile.sm', cli), self.assertRaisesRegex(RuntimeError, error):
                reconcile(new)
            self.assertTrue(self.link.is_symlink())
        self.assertFalse(link.is_symlink())
        self.assertTrue((link / 'SKILL.md').exists())

    def test_concurrent_processes_and_no_rpc_output(self):
        manifest = self.home / 'manifest.json'
        manifest.write_text(json.dumps(self.m))
        processes = [self.enterContext(subprocess.Popen(
            [sys.executable, 'profile.py', manifest], stdout=subprocess.PIPE)) for _ in range(3)]
        for process in processes:
            self.assertEqual(process.communicate(timeout=30)[0], b'')
            self.assertEqual(process.returncode, 0)
        self.assertEqual(len(sm('skills', 'list')), 1)
        self.assertTrue(self.link.is_symlink())
