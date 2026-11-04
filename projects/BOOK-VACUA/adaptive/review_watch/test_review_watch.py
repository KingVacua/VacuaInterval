import copy
import subprocess
import tempfile
import unittest
from pathlib import Path
import review_watch as w

BIBLE = 'projects/BOOK-VACUA/WORKING-BIBLE.md'
CHAR = 'contexts/BOOK-VACUA/characters/SYNTHETIC.md'
SCENE = 'contexts/BOOK-VACUA/scenes/SYNTHETIC.md'
SOURCE = 'contexts/BOOK-VACUA/sources/SYNTHETIC.md'

def make_fixture():
    sources = {p: '3'*40 for p in sorted(w.CORE | {CHAR, SCENE, SOURCE})}
    deps = [[BIBLE, CHAR, SCENE, SOURCE], [BIBLE, 'canon/BRAIN.md'],
            [BIBLE, 'canon/BRAIN.md'], [BIBLE, CHAR], [BIBLE, CHAR],
            [BIBLE, 'canon/BRAIN.md', SCENE]]
    return {'schema_version': 1, 'project_id': 'BOOK-VACUA',
            'review_path': 'contexts/BOOK-VACUA/conflicts/SYNTHETIC-REVIEW.md',
            'review_blob': '2'*40, 'source_commit': '1'*40,
            'scope_complete': False, 'sources': sources,
            'findings': [{'id': 'C%02d' % (i+1), 'editorial_status': 'OPEN',
                          'dependencies': d} for i, d in enumerate(deps)]}

class Tests(unittest.TestCase):
    def setUp(self):
        self.c = make_fixture()
        self.base = {p: {'blob': h, 'regular': True} for p, h in self.c['sources'].items()}
        self.now = copy.deepcopy(self.base)
        self.now[self.c['review_path']] = {'blob': self.c['review_blob'], 'regular': True}
    def fresh_source_path(self):
        n = 0
        while True:
            p = 'projects/BOOK-VACUA/UNREVIEWED-HILT-FIXTURE-%d.md' % n
            if p not in self.base and p not in self.now and p != self.c['review_path']:
                return p
            n += 1
    def assess(self):
        return w.evaluate(self.c, self.base, self.now, 'a'*40)
    def findings(self, report):
        return {f['finding_id']: f for f in report['findings']}
    def add_new(self):
        p = self.fresh_source_path()
        self.assertNotIn(p, self.base)
        self.assertNotIn(p, self.now)
        self.assertTrue(w.in_scope(p, self.c['review_path']))
        self.now[p] = {'blob': 'b'*40, 'regular': True}
        return p
    def test_unchanged_is_not_publication_approval(self):
        r = self.assess()
        self.assertEqual(r['status'], 'CURRENT_WITHIN_DECLARED_SCOPE')
        self.assertFalse(r['publication_ready'])
        self.assertTrue(all(f['editorial_status'] == 'OPEN' for f in r['findings']))
    def test_new_hilt_addendum_reopens_coverage(self):
        p = self.add_new(); r = self.assess()
        self.assertIn(p, r['added_sources'])
        self.assertTrue(all(f['freshness'] == 'REASSESSMENT_REQUIRED' for f in r['findings']))
    def test_deleted_source_blocks(self):
        self.assertIn(BIBLE, self.now); del self.now[BIBLE]
        self.assertEqual(self.assess()['status'], 'BLOCKED_MISSING_SOURCE')
    def test_changed_policy_invalidates(self):
        self.assertNotEqual(self.now['canon/BRAIN.md']['blob'], 'c'*40)
        self.now['canon/BRAIN.md']['blob'] = 'c'*40
        self.assertTrue(all(f['freshness'] == 'REASSESSMENT_REQUIRED' for f in self.assess()['findings']))
    def test_changed_scene_affects_dependencies(self):
        self.assertNotEqual(self.now[SCENE]['blob'], 'c'*40)
        self.now[SCENE]['blob'] = 'c'*40; f = self.findings(self.assess())
        self.assertEqual(f['C01']['freshness'], 'REASSESSMENT_REQUIRED')
        self.assertEqual(f['C04']['freshness'], 'CURRENT_WITHIN_DECLARED_SCOPE')
    def test_tampered_review_blocks(self):
        self.assertNotEqual(self.c['review_blob'], 'd'*40)
        self.now[self.c['review_path']]['blob'] = 'd'*40
        with self.assertRaises(w.Blocked): self.assess()
    def test_wrong_baseline_blocks(self):
        self.base['canon/BRAIN.md']['blob'] = 'e'*40
        with self.assertRaises(w.Blocked): self.assess()
    def test_no_self_resolution(self):
        self.c['findings'][0]['editorial_status'] = 'RESOLVED'
        with self.assertRaises(w.Blocked): self.assess()
    def test_unknown_dependency(self):
        self.c['findings'][0]['dependencies'].append('other/project.md')
        with self.assertRaises(w.Blocked): self.assess()
    def test_cross_project_denied(self):
        self.c['sources']['projects/OTHER/x.md'] = 'a'*40
        with self.assertRaises(w.Blocked): self.assess()
    def test_symlink_source_blocks(self):
        self.now['canon/BRAIN.md']['regular'] = False
        with self.assertRaises(w.Blocked): self.assess()
    def test_registry_unknown_fields(self):
        self.c['automatic_approval'] = True
        with self.assertRaises(w.Blocked): self.assess()
    def test_duplicate_finding(self):
        self.c['findings'].append(copy.deepcopy(self.c['findings'][0]))
        with self.assertRaises(w.Blocked): self.assess()
    def test_traversal_denied(self):
        self.c['sources']['projects/BOOK-VACUA/../OTHER.md'] = 'a'*40
        with self.assertRaises(w.Blocked): self.assess()
    def test_stable_task_ids(self):
        self.assertEqual(self.assess(), self.assess())
    def test_generated_index_does_not_invalidate(self):
        self.now['contexts/BOOK-VACUA/INDEX.md'] = {'blob': 'd'*40, 'regular': True}
        self.assertEqual(self.assess()['status'], 'CURRENT_WITHIN_DECLARED_SCOPE')
    def test_new_conflict_record_detected(self):
        self.now['contexts/BOOK-VACUA/conflicts/new.md'] = {'blob': 'd'*40, 'regular': True}
        self.assertEqual(self.assess()['status'], 'REASSESSMENT_REQUIRED')
    def test_real_git_tree_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); p = root/'projects/BOOK-VACUA/a.md'
            p.parent.mkdir(parents=True); p.write_text('synthetic')
            def git(*args):
                return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.DEVNULL).decode().strip()
            git('init', '-q'); git('config', 'user.name', 'Synthetic test')
            git('config', 'user.email', 'fixture@example.invalid')
            git('add', '.'); git('commit', '-qm', 'fixture')
            self.assertTrue(w.tree(root, git('rev-parse', 'HEAD'))['projects/BOOK-VACUA/a.md']['regular'])
    def test_new_source_revision_changes_task_identity(self):
        p = self.add_new(); first = self.findings(self.assess())['C01']['task_id']
        self.now[p]['blob'] = 'c'*40
        self.assertNotEqual(first, self.findings(self.assess())['C01']['task_id'])
    def test_new_structured_note_detected(self):
        p = 'contexts/BOOK-VACUA/sources/new.json'
        self.assertNotIn(p, self.base); self.assertNotIn(p, self.now)
        self.now[p] = {'blob': 'b'*40, 'regular': True}
        self.assertIn(p, self.assess()['added_sources'])
    def test_helper_avoids_baseline_collision(self):
        p = self.fresh_source_path(); self.base[p] = {'blob': 'b'*40, 'regular': True}
        self.assertNotEqual(p, self.fresh_source_path())
    def test_helper_avoids_current_tree_collision(self):
        p = self.fresh_source_path(); self.now[p] = {'blob': 'b'*40, 'regular': True}
        self.assertNotEqual(p, self.fresh_source_path())
    def test_helper_avoids_review_path(self):
        p = self.fresh_source_path(); self.c['review_path'] = p
        self.assertNotEqual(p, self.fresh_source_path())
    def test_fixture_factory_returns_independent_records(self):
        other = make_fixture(); self.c['findings'][0]['dependencies'].append('changed')
        self.assertNotIn('changed', other['findings'][0]['dependencies'])
    def test_finding_order_does_not_change_semantics(self):
        first = self.findings(self.assess()); self.c['findings'].reverse()
        self.assertEqual(first, self.findings(self.assess()))
    def test_new_review_edit_renew_edit_lifecycle(self):
        self.assertEqual(self.assess()['status'], 'CURRENT_WITHIN_DECLARED_SCOPE')
        p = self.add_new()
        self.assertEqual(self.assess()['status'], 'REASSESSMENT_REQUIRED')
        self.c['sources'][p] = self.now[p]['blob']
        self.base = {q: copy.deepcopy(r) for q, r in self.now.items() if q != self.c['review_path']}
        self.c['source_commit'] = '4'*40; self.c['review_blob'] = '5'*40
        self.now[self.c['review_path']]['blob'] = '5'*40
        self.assertEqual(self.assess()['status'], 'CURRENT_WITHIN_DECLARED_SCOPE')
        self.now[p]['blob'] = '6'*40
        self.assertEqual(self.assess()['status'], 'REASSESSMENT_REQUIRED')
        self.assertFalse(self.assess()['publication_ready'])

if __name__ == '__main__': unittest.main()
