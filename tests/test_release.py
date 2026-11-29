import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import deploy
from grocery import Store
from release import export_source, verified_revision, verify_source


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()/'repo'
        self.root.mkdir()
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Release Test')
        self.git('config', 'user.email', 'release@example.invalid')
        (self.root/'.gitignore').write_text('runtime/\n')
        (self.root/'app.py').write_text('print("version one")\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')
        self.sha = self.git('rev-parse', 'HEAD')
        self.git('update-ref', 'refs/remotes/origin/main', self.sha)

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True).strip()

    def test_rejects_dirty_branch_and_unpublished_commit(self):
        self.assertEqual(verified_revision(self.root, fetch=False), self.sha)
        (self.root/'app.py').write_text('changed\n')
        with self.assertRaisesRegex(RuntimeError, 'clean'):
            verified_revision(self.root, fetch=False)
        self.git('add', 'app.py'); self.git('commit', '-qm', 'not published')
        with self.assertRaisesRegex(RuntimeError, 'origin/main'):
            verified_revision(self.root, fetch=False)
        self.git('switch', '-qc', 'feature')
        with self.assertRaisesRegex(RuntimeError, 'only from main'):
            verified_revision(self.root, fetch=False)

    def test_export_contains_committed_source_only_and_detects_tampering(self):
        runtime = self.root/'runtime'; runtime.mkdir()
        (runtime/'private.env').write_text('private test setting\n')
        (self.root/'app.py').write_text('uncommitted\n')
        destination = Path(self.temp.name)/'export'
        manifest = export_source(self.root, self.sha, destination)
        self.assertEqual((destination/'app.py').read_text(), 'print("version one")\n')
        self.assertFalse((destination/'runtime').exists())
        verify_source(destination, manifest)
        (destination/'app.py').write_text('tampered\n')
        with self.assertRaisesRegex(RuntimeError, 'app.py'):
            verify_source(destination, manifest)

    def test_deployment_failure_restores_previous_container(self):
        runtime = self.root/'runtime'; runtime.mkdir()
        Store(runtime/'health.sqlite')
        (runtime/'service.env').write_text('PUBLIC_ORIGIN=https://sunday.example.test\n')
        (self.root/'data').mkdir()
        (self.root/'data/movement-catalogue.sqlite').write_bytes(b'local fixture')
        calls = []
        native_run = subprocess.run

        def execute(args, **kwargs):
            if args[0] == 'docker':
                return subprocess.CompletedProcess(args, 0)
            return native_run(args, **kwargs)

        def command(*args, **kwargs):
            calls.append(args)
            if args[:2] == ('docker', 'stop'):
                source = next((runtime/'releases').glob('*/source'))
                self.assertTrue((source/'runtime').is_dir())
                self.assertTrue((source/'data/movement-catalogue.sqlite').is_file())
                self.assertTrue(any(c[:3] == ('docker', 'run', '--rm') for c in calls))
            if args[:2] == ('docker', 'run') and '--name' in args:
                raise RuntimeError('candidate failed to start')
            return 'test-image'

        with patch.dict('os.environ', {'SUNDAY_DEPLOY_ROOT': str(self.root), 'SUNDAY_IMAGE': 'test'}), \
             patch.object(deploy, 'verified_revision', return_value=self.sha), \
             patch.object(deploy, 'run', side_effect=command), \
             patch.object(deploy.subprocess, 'run', side_effect=execute):
            with self.assertRaisesRegex(RuntimeError, 'candidate failed'):
                deploy.main(self.root)
        self.assertIn(('docker', 'start', 'grocery-service'), calls)
        rename_back = [c for c in calls if c[:2] == ('docker', 'rename') and c[-1] == 'grocery-service']
        self.assertEqual(len(rename_back), 1)
        self.assertFalse((runtime/'current-release.json').exists())
        self.assertEqual(len(list((runtime/'releases').glob('*/databases/health.sqlite'))), 1)
