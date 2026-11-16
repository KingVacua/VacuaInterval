import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('release_monitor', ROOT / 'release_monitor.py')
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)

class MonitorTests(unittest.TestCase):
    def test_empty_not_authorized(self):
        self.assertEqual(monitor.check_summary([])['required_checks_satisfied'], 'NOT_EVALUATED')
    def test_duplicate_names_not_collapsed(self):
        checks = [{'id': 1, 'name': 'test', 'status': 'completed', 'conclusion': 'success'}, {'id': 2, 'name': 'test', 'status': 'queued'}]
        self.assertEqual(monitor.check_summary(checks)['observed'], 2)
        self.assertEqual(monitor.check_summary(checks)['unfinished'], 1)
    def test_stale_approval(self):
        reviews = [{'user': {'login': 'a'}, 'state': 'APPROVED', 'commit_id': 'old', 'submitted_at': '1'}]
        self.assertEqual(monitor.review_summary(reviews, 'new')['current_sha_approvals'], 0)
    def test_change_request_overrides(self):
        reviews = [{'user': {'login': 'a'}, 'state': 'APPROVED', 'commit_id': 'x', 'submitted_at': '1'}, {'user': {'login': 'a'}, 'state': 'CHANGES_REQUESTED', 'commit_id': 'x', 'submitted_at': '2'}]
        self.assertEqual(monitor.review_summary(reviews, 'x')['change_requests'], 1)
    def test_no_policy_certification(self):
        self.assertEqual(monitor.review_summary([], 'x')['policy_satisfied'], 'NOT_EVALUATED')
