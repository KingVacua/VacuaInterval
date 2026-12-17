"""Tests for refresh_registry.py: the baseline check must fail loud on drift.

Each test builds a throwaway Git repository with the same folder layout as the
real one, copies the two scripts into it, and runs the check as a subprocess.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REL = Path('projects/BOOK-VACUA/adaptive/review_watch')
NOTE = 'projects/BOOK-VACUA/NOTE.md'
REVIEW = 'contexts/BOOK-VACUA/conflicts/REVIEW.md'
CORE = ('canon/BRAIN.md', 'canon/BOOK-VACUA-TRUSTED-INJECTIONS.md',
        'projects/BOOK-VACUA/WORKING-BIBLE.md')
FILES = {CORE[0]: '# brain\n', CORE[1]: '# trusted\n', CORE[2]: '# bible\n',
         NOTE: '# note\n', REVIEW: '# review\n'}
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


class RefreshRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.watch = self.repo / REL
        self.watch.mkdir(parents=True)
        for name in ('refresh_registry.py', 'review_watch.py'):
            shutil.copy(HERE / name, self.watch / name)
        for path, text in FILES.items():
            target = self.repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding='utf-8')
        git(self.repo, 'init', '-q', '-b', 'main')
        self.commit('initial')
        self.write_registry()

    def commit(self, message):
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', message)
        return git(self.repo, 'rev-parse', 'HEAD')

    def blob(self, path):
        return git(self.repo, 'hash-object', str(self.repo / path))

    def write_registry(self, sources=None, head=None):
        data = {
            'schema_version': 1,
            'project_id': 'BOOK-VACUA',
            'review_path': REVIEW,
            'review_blob': self.blob(REVIEW),
            'source_commit': head or git(self.repo, 'rev-parse', 'HEAD'),
            'scope_complete': False,
            'sources': sources or {path: self.blob(path) for path in (*CORE, NOTE)},
            'findings': [{'id': 'C01', 'editorial_status': 'OPEN', 'dependencies': [NOTE]}],
        }
        (self.watch / 'registry.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')

    def check(self, *args):
        return run([sys.executable, str(self.watch / 'refresh_registry.py'), *args], self.repo)

    def test_current_baseline_passes(self):
        done = self.check('--check')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('registry baseline is current', done.stdout)

    def test_changed_source_fails_and_names_the_new_line(self):
        path = self.repo / NOTE
        path.write_text('# note changed\n', encoding='utf-8')
        head = self.commit('change note')
        done = self.check('--check')
        self.assertEqual(done.returncode, 1)
        self.assertIn(NOTE, done.stdout)
        self.assertIn(self.blob(NOTE), done.stdout)
        self.assertIn('"source_commit": "' + head + '"', done.stdout)

        wrote = self.check('--write')
        self.assertEqual(wrote.returncode, 0, wrote.stdout + wrote.stderr)
        registry = json.loads((self.watch / 'registry.json').read_text(encoding='utf-8'))
        self.assertEqual(registry['sources'][NOTE], self.blob(NOTE))
        self.assertEqual(registry['source_commit'], head)
        self.assertEqual(self.check('--check').returncode, 0)

    def test_stale_source_commit_fails_even_when_sources_match_head(self):
        path = self.repo / NOTE
        path.write_text('# note changed\n', encoding='utf-8')
        self.commit('change note')
        data = json.loads((self.watch / 'registry.json').read_text(encoding='utf-8'))
        data['sources'][NOTE] = self.blob(NOTE)
        (self.watch / 'registry.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
        self.commit('update source line only')
        done = self.check('--check')
        self.assertEqual(done.returncode, 1)
        self.assertIn('source_commit', done.stdout)
        self.assertIn('K-19', done.stdout)
        self.assertIn(NOTE, done.stdout)

        wrote = self.check('--write')
        self.assertEqual(wrote.returncode, 0, wrote.stdout + wrote.stderr)
        registry = json.loads((self.watch / 'registry.json').read_text(encoding='utf-8'))
        self.assertEqual(registry['source_commit'], git(self.repo, 'rev-parse', 'HEAD'))
        self.assertEqual(self.check('--check').returncode, 0)

    def test_new_in_scope_source_fails_and_write_refuses(self):
        new = self.repo / 'projects/BOOK-VACUA/NEW.md'
        new.write_text('# new\n', encoding='utf-8')
        self.commit('add new doc')
        before = (self.watch / 'registry.json').read_text(encoding='utf-8')
        done = self.check('--check')
        self.assertEqual(done.returncode, 1)
        self.assertIn('projects/BOOK-VACUA/NEW.md', done.stdout)
        self.assertIn('needs a coverage decision', done.stdout)

        wrote = self.check('--write')
        self.assertEqual(wrote.returncode, 1)
        self.assertIn('refusing to write', wrote.stdout)
        self.assertEqual((self.watch / 'registry.json').read_text(encoding='utf-8'), before)

    def test_removed_source_fails_and_write_refuses(self):
        git(self.repo, 'rm', '-q', NOTE)
        self.commit('remove note')
        done = self.check('--check')
        self.assertEqual(done.returncode, 1)
        self.assertIn('needs a review decision', done.stdout)
        self.assertEqual(self.check('--write').returncode, 1)

    def test_hint_accepts_a_plain_list_of_new_paths(self):
        import refresh_registry
        text = refresh_registry.hint({'source_commit': 'x' * 40}, 'y' * 40, {},
                                    [], ['projects/BOOK-VACUA/NEW.md'])
        self.assertIn('projects/BOOK-VACUA/NEW.md', text)
        self.assertIn('needs a coverage decision', text)

    def test_wrong_repository_root_blocks_the_check(self):
        nested = self.repo / 'nested'
        for path in (REL,):
            (nested / path).mkdir(parents=True)
            for name in ('refresh_registry.py', 'review_watch.py', 'registry.json'):
                shutil.copy(self.watch / name, nested / path / name)
        done = run([sys.executable, str(nested / REL / 'refresh_registry.py'), '--check'], self.repo)
        self.assertEqual(done.returncode, 1)
        self.assertIn('UNEXPECTED_REPO_ROOT', done.stdout)


if __name__ == '__main__':
    unittest.main()
