"""Live-registry and Git-history integration checks; not synthetic rule tests."""
import unittest
from pathlib import Path
import refresh_registry
import review_watch as w

class RegistryIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[4]
        self.c = w.registry(Path(__file__).with_name('registry.json'))
    def test_actual_registry_preserves_partial_open_review(self):
        self.assertFalse(self.c['scope_complete'])
        self.assertTrue(all(f['editorial_status'] == 'OPEN' for f in self.c['findings']))
    def test_actual_registered_baseline_bindings(self):
        before = w.tree(self.root, self.c['source_commit'])
        for path, blob in self.c['sources'].items():
            with self.subTest(path=path):
                self.assertIn(path, before)
                self.assertTrue(before[path]['regular'])
                self.assertEqual(before[path]['blob'], blob)
    def test_checkout_tree_freshness(self):
        head = w.git(self.root, 'rev-parse', 'HEAD').decode().strip()
        report = w.evaluate(self.c, w.tree(self.root, self.c['source_commit']),
                            w.tree(self.root, head), head, w.reader(self.root))
        detail = {k: report[k] for k in ('status', 'added_sources', 'intake_pending_sources', 'changed_sources',
                                         'removed_sources', 'missing_registered_sources')}
        hint = refresh_registry.hint(self.c, head, report['plan']['changed'],
                                     report['removed_sources'], report['added_sources'])
        self.assertIn(report['status'], ('CURRENT_WITHIN_DECLARED_SCOPE', 'PENDING_COVERAGE'),
                      str(detail) + '\n' + hint)
        self.assertFalse(report['publication_ready'])

if __name__ == '__main__': unittest.main()
