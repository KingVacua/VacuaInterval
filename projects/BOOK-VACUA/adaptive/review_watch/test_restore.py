"""Tests for restore.py: it puts back a missing guard file and nothing else."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REL = Path('projects/BOOK-VACUA/adaptive/review_watch')
GUARD = 'guard.txt'
ENV = {'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_SYSTEM': '/dev/null',
       'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.invalid',
       'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.invalid'}


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=ENV)


def git(cwd, *args):
    done = run(['git', *args], cwd)
    if done.returncode:
        raise AssertionError('git ' + ' '.join(args) + ' failed: ' + done.stderr)
    return done.stdout.strip()


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.watch = self.repo / REL
        self.watch.mkdir(parents=True)
        shutil.copy(HERE / 'restore.py', self.watch / 'restore.py')
        (self.watch / GUARD).write_text('recorded guard\n', encoding='utf-8')
        git(self.repo, 'init', '-q', '-b', 'main')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'guard')
        self.blob = git(self.repo, 'hash-object', str(self.watch / GUARD))
        self.write_manifest()

    def write_manifest(self, files=None):
        data = {'schema_version': 1, 'files': files if files is not None else {GUARD: self.blob}}
        (self.watch / 'restore-manifest.json').write_text(json.dumps(data), encoding='utf-8')

    def restore(self, *args):
        return run([sys.executable, str(self.watch / 'restore.py'), *args], self.repo)

    def test_intact_file_passes(self):
        done = self.restore('--check')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(GUARD + ': intact', done.stdout)

    def test_missing_file_is_reported_and_restored(self):
        path = self.watch / GUARD
        path.unlink()
        checked = self.restore('--check')
        self.assertEqual(checked.returncode, 1)
        self.assertIn(GUARD + ': missing', checked.stdout)
        done = self.restore('--restore')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(path.read_text(encoding='utf-8'), 'recorded guard\n')
        self.assertEqual(git(self.repo, 'hash-object', str(path)), self.blob)
        self.assertEqual(self.restore('--check').returncode, 0)

    def test_modified_file_is_not_overwritten(self):
        path = self.watch / GUARD
        path.write_text('my own edit\n', encoding='utf-8')
        checked = self.restore('--check')
        self.assertEqual(checked.returncode, 1)
        self.assertIn(GUARD + ': modified', checked.stdout)
        done = self.restore('--restore')
        self.assertEqual(done.returncode, 1)
        self.assertIn('a person must look at: ' + GUARD, done.stdout)
        self.assertEqual(path.read_text(encoding='utf-8'), 'my own edit\n')

    def test_manifest_cannot_name_a_path_with_a_slash(self):
        self.write_manifest({GUARD: self.blob, 'sub/' + GUARD: self.blob})
        done = self.restore('--check')
        self.assertEqual(done.returncode, 1)
        self.assertIn('MANIFEST_PATH', done.stdout)

    def test_wrong_repository_root_blocks(self):
        nested = self.repo / 'nested'
        for path in (REL,):
            (nested / path).mkdir(parents=True)
            for name in ('restore.py', 'restore-manifest.json', GUARD):
                shutil.copy(self.watch / name, nested / path / name)
        done = run([sys.executable, str(nested / REL / 'restore.py'), '--check'], self.repo)
        self.assertEqual(done.returncode, 1)
        self.assertIn('UNEXPECTED_REPO_ROOT', done.stdout)


if __name__ == '__main__':
    unittest.main()
