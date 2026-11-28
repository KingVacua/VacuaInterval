"""Regression coverage for legitimate source drift and invalid review evidence."""
import copy
import unittest
from pathlib import Path

import review_watch as watch


class ReviewWatchFutureProofTests(unittest.TestCase):
    def setUp(self):
        self.registry = watch.registry(Path(__file__).with_name('registry.json'))
        self.before = {p: {'blob': sha, 'regular': True}
                       for p, sha in self.registry['sources'].items()}
        self.review = self.registry['review_path']
        self.before[self.review] = {'blob': self.registry['review_blob'], 'regular': True}
        self.now = copy.deepcopy(self.before)

    def report(self):
        return watch.evaluate(self.registry, self.before, self.now, 'a' * 40)

    def test_new_source_requires_coverage_without_publication_approval(self):
        path = 'projects/BOOK-VACUA/FUTURE-ADDENDUM-FIXTURE.md'
        self.now[path] = {'blob': 'b' * 40, 'regular': True}
        report = self.report()
        self.assertEqual(report['status'], 'REASSESSMENT_REQUIRED')
        self.assertEqual(report['added_sources'], [path])
        self.assertFalse(report['publication_ready'])
        self.assertFalse(report['review_scope_complete'])
        for finding in report['findings']:
            self.assertEqual(finding['editorial_status'], 'OPEN')
            self.assertIn('NEW_SOURCE_COVERAGE_REQUIRED', finding['reasons'])

    def test_nested_tool_document_does_not_stale_review(self):
        self.now['projects/BOOK-VACUA/tooling/README.md'] = {'blob': 'b' * 40, 'regular': True}
        self.assertEqual(self.report()['status'], 'CURRENT_WITHIN_DECLARED_SCOPE')

    def test_core_edit_requires_reassessment(self):
        path = 'canon/BRAIN.md'
        self.now[path]['blob'] = 'b' * 40
        report = self.report()
        self.assertEqual(report['status'], 'REASSESSMENT_REQUIRED')
        self.assertEqual(report['changed_sources'], [path])
        for finding in report['findings']:
            self.assertIn('CORE_SOURCE_CHANGED', finding['reasons'])

    def test_rename_reports_both_paths_and_blocks_missing_binding(self):
        old = 'projects/BOOK-VACUA/WORKING-BIBLE.md'
        new = 'projects/BOOK-VACUA/WORKING-BIBLE-MOVED-FIXTURE.md'
        self.now[new] = self.now.pop(old)
        report = self.report()
        self.assertEqual(report['status'], 'BLOCKED_MISSING_SOURCE')
        self.assertEqual(report['added_sources'], [new])
        self.assertEqual(report['removed_sources'], [old])
        self.assertEqual(report['missing_registered_sources'], [old])

    def test_nonregular_source_blocks_even_if_blob_matches(self):
        self.now['canon/BRAIN.md']['regular'] = False
        with self.assertRaisesRegex(watch.Blocked, '^NONREGULAR_SOURCE$'):
            self.report()

    def test_modified_checkpoint_blocks(self):
        self.now[self.review]['blob'] = 'b' * 40
        with self.assertRaisesRegex(watch.Blocked, '^REVIEW_MISSING_OR_MODIFIED$'):
            self.report()

    def test_baseline_blob_mismatch_blocks(self):
        self.before['canon/BRAIN.md']['blob'] = 'b' * 40
        with self.assertRaisesRegex(watch.Blocked, '^BASELINE_SOURCE_MISMATCH$'):
            self.report()
