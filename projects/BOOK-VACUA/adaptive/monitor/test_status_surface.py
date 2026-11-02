import copy
from datetime import datetime, timezone
import json
import unittest
from status_surface import project_status

class StatusSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 2, 5, tzinfo=timezone.utc)
        self.feed = {'repository': 'KingVacua/VacuaInterval', 'phase': 'POLL_OK',
                     'last_successful_poll': '2026-11-02T04:59:00Z', 'pending_alerts': 0,
                     'latest': {'bridge.yml': {'id': 12, 'run_attempt': 1, 'status': 'completed', 'conclusion': 'success'}}}
    def project(self):
        return project_status(self.feed, ['bridge.yml'], now=self.now)
    def test_current_pass(self):
        r = self.project()
        self.assertEqual(r['monitor_health'], 'CURRENT')
        self.assertEqual(r['workflow_summary'], 'PASSED')
        self.assertFalse(r['deployment_verified'])
    def test_failed_workflow_not_healthy_poll(self):
        self.feed['latest']['bridge.yml']['conclusion'] = 'failure'
        self.assertEqual(self.project()['workflow_summary'], 'FAILED')
    def test_observed_time_cannot_hide_stale_poll(self):
        self.feed['last_successful_poll'] = '2026-11-01T00:00:00Z'
        self.feed['observed_at'] = self.now.isoformat()
        self.assertEqual(self.project()['monitor_health'], 'STALE')
    def test_future_clock(self):
        self.feed['last_successful_poll'] = '2026-11-03T00:00:00Z'
        self.assertEqual(self.project()['monitor_health'], 'INVALID_TIME')
    def test_degraded_overrides_old_success(self):
        self.feed['phase'] = 'DEGRADED'
        self.assertEqual(self.project()['workflow_summary'], 'DEGRADED')
    def test_missing_coverage_unknown(self):
        self.feed['latest'] = {}
        self.assertEqual(self.project()['workflow_summary'], 'INCOMPLETE')
    def test_skipped_not_passed(self):
        self.feed['latest']['bridge.yml']['conclusion'] = 'skipped'
        self.assertEqual(self.project()['workflow_summary'], 'INCOMPLETE')
    def test_pending_delivery_separate(self):
        self.feed['pending_alerts'] = 2
        self.assertEqual(self.project()['alert_delivery'], 'PENDING')
        self.assertEqual(self.project()['workflow_summary'], 'PASSED')
    def test_secret_and_logs_not_projected_or_mutated(self):
        self.feed.update(token='SECRET', logs='SECRET', error_class='SECRET')
        before = copy.deepcopy(self.feed)
        self.assertNotIn('SECRET', json.dumps(self.project()))
        self.assertEqual(before, self.feed)
    def test_scope_denied(self):
        self.feed['repository'] = 'other/repo'
        with self.assertRaises(ValueError): self.project()
    def test_invalid_timestamp_unknown(self):
        self.feed['last_successful_poll'] = 'broken'
        self.assertEqual(self.project()['monitor_health'], 'UNKNOWN')
    def test_bad_coverage_denied(self):
        with self.assertRaises(ValueError): project_status(self.feed, ['../bad.yml'], now=self.now)

if __name__ == '__main__':
    unittest.main()
