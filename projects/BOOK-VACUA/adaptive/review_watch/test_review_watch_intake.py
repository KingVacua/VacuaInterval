"""Intake policy: new OPEN working material is pending, never reviewed; anything else still blocks."""
import copy
import subprocess
import tempfile
import unittest
from pathlib import Path

import review_watch as w
from test_review_watch_rules import make_fixture

ADDENDUM = ('# Working Bible Addendum: Example\n\nRecord: BOOK-VACUA-DEV-X\nProject: BOOK-VACUA\n'
            'Status: OPEN working Bible material, not LOCKED canon.\nParent: projects/BOOK-VACUA/WORKING-BIBLE.md\n\n## 1. Direction\n- Open.\n')
NEW = 'projects/BOOK-VACUA/NEW-ADDENDUM-FIXTURE.md'


class IntakeRuleTests(unittest.TestCase):
    def test_accepts_open_working_material_including_not_locked_wording(self):
        self.assertTrue(w.intake_ok(NEW, ADDENDUM))
        for status in ('OPEN', 'PROPOSED', 'DRAFT'):
            self.assertTrue(w.intake_ok(NEW, 'Status: %s\n' % status))

    def test_rejects_missing_duplicate_or_wrong_status(self):
        for text in ('no header\n', 'Status: LOCKED\n', 'Status: OPEN, LOCKED canon\n', 'Status: RESOLVED\n',
                     'Status: OPEN\nStatus: DRAFT\n', 'Notes\n' * 50 + 'Status: OPEN\n', 'status: open\n'):
            self.assertFalse(w.intake_ok(NEW, text), text[:30])

    def test_rejects_override_claims_anywhere(self):
        for word in ('Supersedes', 'Overrides', 'Replaces', 'Resolves', 'supersedes'):
            self.assertFalse(w.intake_ok(NEW, ADDENDUM + '\n%s: something\n' % word))

    def test_rejects_wrong_type_or_location(self):
        for path in ('projects/BOOK-VACUA/x.json', 'projects/BOOK-VACUA/sub/x.md', 'canon/BRAIN.md',
                     'projects/BOOK-VACUA/WORKING-BIBLE.md', 'contexts/BOOK-VACUA/conflicts/x.md',
                     'contexts/BOOK-VACUA/canon/x.md', 'contexts/BOOK-VACUA/sources/x.json'):
            self.assertFalse(w.intake_ok(path, ADDENDUM), path)
        self.assertTrue(w.intake_ok('contexts/BOOK-VACUA/scenes/x.md', ADDENDUM))


class IntakeEvaluateTests(unittest.TestCase):
    def setUp(self):
        self.c = make_fixture()
        self.base = {p: {'blob': h, 'regular': True} for p, h in self.c['sources'].items()}
        self.now = copy.deepcopy(self.base)
        self.now[self.c['review_path']] = {'blob': self.c['review_blob'], 'regular': True}
        self.files = {}

    def add(self, path, text=ADDENDUM, blob=None):
        blob = blob or ('%040x' % (len(self.files) + 1))
        self.now[path] = {'blob': blob, 'regular': True}
        self.files[blob] = text if isinstance(text, bytes) else text.encode()
        return path

    def run_eval(self, with_reader=True):
        return w.evaluate(self.c, self.base, self.now, 'a' * 40, self.files.__getitem__ if with_reader else None)

    def test_eligible_addition_is_pending_not_approved(self):
        self.add(NEW)
        report = self.run_eval()
        self.assertEqual(report['status'], 'PENDING_COVERAGE')
        self.assertEqual(report['intake_pending_sources'], [NEW])
        self.assertFalse(report['publication_ready'])
        self.assertFalse(report['review_scope_complete'])
        for finding in report['findings']:
            self.assertEqual((finding['editorial_status'], finding['freshness']), ('OPEN', 'PENDING_COVERAGE'))
            self.assertEqual(finding['reasons'], ['NEW_SOURCE_INTAKE_PENDING'])

    def test_no_reader_fails_closed(self):
        self.add(NEW)
        self.assertEqual(self.run_eval(False)['status'], 'REASSESSMENT_REQUIRED')

    def test_any_ineligible_file_still_blocks(self):
        self.add(NEW); self.add('projects/BOOK-VACUA/OTHER.md', 'no header')
        report = self.run_eval()
        self.assertEqual(report['status'], 'REASSESSMENT_REQUIRED')
        self.assertTrue(all('NEW_SOURCE_COVERAGE_REQUIRED' in f['reasons'] for f in report['findings']))

    def test_addition_cannot_mask_existing_change_or_removal(self):
        self.add(NEW); self.now['canon/BRAIN.md']['blob'] = 'c' * 40
        self.assertEqual(self.run_eval()['status'], 'REASSESSMENT_REQUIRED')
        self.now['canon/BRAIN.md']['blob'] = self.base['canon/BRAIN.md']['blob']
        del self.now[SCENE]
        self.assertEqual(self.run_eval()['status'], 'BLOCKED_MISSING_SOURCE')

    def test_json_conflict_and_canon_room_additions_block(self):
        for path in ('contexts/BOOK-VACUA/sources/n.json', 'contexts/BOOK-VACUA/conflicts/n.md', 'contexts/BOOK-VACUA/canon/n.md'):
            self.setUp(); self.add(path)
            self.assertEqual(self.run_eval()['status'], 'REASSESSMENT_REQUIRED', path)

    def test_unreadable_oversize_and_non_utf8_fail_closed(self):
        self.add(NEW, b'\xff\xfe Status: OPEN\n')
        self.assertEqual(self.run_eval()['status'], 'REASSESSMENT_REQUIRED')
        self.setUp(); self.add(NEW)
        def broken(blob): raise w.Blocked('GIT_READ_FAILED')
        self.assertEqual(w.evaluate(self.c, self.base, self.now, 'a' * 40, broken)['status'], 'REASSESSMENT_REQUIRED')

    def test_intake_flood_is_capped(self):
        for n in range(w.INTAKE_MAX_FILES):
            self.add('projects/BOOK-VACUA/N%02d.md' % n)
        self.assertEqual(self.run_eval()['status'], 'PENDING_COVERAGE')
        self.add('projects/BOOK-VACUA/N99.md')
        report = self.run_eval()
        self.assertEqual(report['status'], 'REASSESSMENT_REQUIRED')
        self.assertEqual(len(report['intake_pending_sources']), w.INTAKE_MAX_FILES)

    def test_task_identity_follows_pending_revision(self):
        self.add(NEW, blob='1' * 40); first = self.run_eval()['findings'][0]['task_id']
        self.files['2' * 40] = self.files['1' * 40]; self.now[NEW]['blob'] = '2' * 40
        self.assertNotEqual(first, self.run_eval()['findings'][0]['task_id'])

    def test_editing_a_pending_file_into_an_override_blocks(self):
        self.add(NEW, blob='1' * 40); self.assertEqual(self.run_eval()['status'], 'PENDING_COVERAGE')
        self.add(NEW, ADDENDUM + 'Supersedes: x\n', blob='2' * 40)
        self.assertEqual(self.run_eval()['status'], 'REASSESSMENT_REQUIRED')


SCENE = 'contexts/BOOK-VACUA/scenes/SYNTHETIC.md'


class RealGitIntakeTest(unittest.TestCase):
    def test_end_to_end_on_a_real_repository(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def git(*a): return subprocess.check_output(['git', '-C', d, *a], stderr=subprocess.DEVNULL).decode().strip()
            def write(rel, text):
                p = root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
            git('init', '-q'); git('config', 'user.name', 't'); git('config', 'user.email', 't@example.invalid')
            review = 'contexts/BOOK-VACUA/conflicts/R.md'
            for rel in sorted(w.CORE) + [review]:
                write(rel, 'content of ' + rel)
            git('add', '.'); git('commit', '-qm', 'base'); base = git('rev-parse', 'HEAD')
            blobs = {rel: git('rev-parse', 'HEAD:' + rel) for rel in w.CORE}
            c = {'schema_version': 1, 'project_id': 'BOOK-VACUA', 'review_path': review,
                 'review_blob': git('rev-parse', 'HEAD:' + review), 'source_commit': base, 'scope_complete': False,
                 'sources': blobs, 'findings': [{'id': 'C01', 'editorial_status': 'OPEN', 'dependencies': sorted(w.CORE)}]}
            write(NEW, ADDENDUM); git('add', '.'); git('commit', '-qm', 'addendum'); head = git('rev-parse', 'HEAD')
            report = w.evaluate(c, w.tree(root, base), w.tree(root, head), head, w.reader(root))
            self.assertEqual((report['status'], report['intake_pending_sources']), ('PENDING_COVERAGE', [NEW]))
            write(NEW, ADDENDUM + 'Supersedes: x\n'); git('add', '.'); git('commit', '-qm', 'edit'); head = git('rev-parse', 'HEAD')
            self.assertEqual(w.evaluate(c, w.tree(root, base), w.tree(root, head), head, w.reader(root))['status'], 'REASSESSMENT_REQUIRED')


if __name__ == '__main__':
    unittest.main()
