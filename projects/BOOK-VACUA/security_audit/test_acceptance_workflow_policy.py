"""Contract tests for acceptance evidence collection without low-trust triggers."""
from pathlib import Path
import unittest
import yaml
from audit import audit

class AcceptanceWorkflowPolicyTests(unittest.TestCase):
    def setUp(self):
        self.path=Path(__file__).resolve().parents[3]/'.github/workflows/book-vacua-acceptance-evidence.yml'
        self.text=self.path.read_text()
        self.doc=yaml.load(self.text,Loader=yaml.BaseLoader)
    def test_no_blocking_policy_findings(self):
        self.assertEqual([f for f in audit(self.text,str(self.path)) if f['severity']=='HIGH'],[])
    def test_only_trusted_collection_triggers(self):
        self.assertEqual(set(self.doc['on']),{'push','schedule','workflow_dispatch'})
        self.assertEqual(self.doc['on']['push']['branches'],['main'])
    def test_collection_schedule_is_bounded(self):
        self.assertEqual(self.doc['on']['schedule'],[{'cron':'23 */6 * * *'}])
    def test_collection_keeps_repository_and_main_guards(self):
        condition=self.doc['jobs']['collect']['if']
        self.assertIn("github.repository == 'KingVacua/VacuaInterval'",condition)
        self.assertIn("github.ref == 'refs/heads/main'",condition)
        for event in ('push','workflow_dispatch','schedule'):
            self.assertIn("github.event_name == '"+event+"'",condition)
    def test_scheduled_collection_does_not_bootstrap_tests(self):
        condition=self.doc['jobs']['bootstrap']['if']
        self.assertNotIn("github.event_name == 'schedule'",condition)
        self.assertIn('inputs.dispatch_tests',condition)
    def test_permissions_remain_narrow(self):
        self.assertEqual(self.doc['permissions'],{'contents':'read'})
        self.assertEqual(self.doc['jobs']['bootstrap']['permissions'],{'contents':'read','actions':'write'})
        self.assertEqual(self.doc['jobs']['collect']['permissions'],{'contents':'read','actions':'read','issues':'write'})
    def test_checkouts_and_timeouts_are_preserved(self):
        # Policy: checkout must stay pinned to a full commit SHA, one per job, with a fixed ref
        # and no persisted credentials. The pinned version may move with dependabot; it must
        # never become a floating tag or branch.
        for job in self.doc['jobs'].values():
            self.assertEqual(job['runs-on'],'ubuntu-24.04')
            self.assertEqual(job['timeout-minutes'],'5')
            checkouts=[s for s in job['steps'] if s.get('uses','').startswith('actions/checkout@')]
            self.assertEqual(len(checkouts),1)
            self.assertRegex(checkouts[0]['uses'],r'^actions/checkout@[0-9a-f]{40}$')
            self.assertEqual(checkouts[0]['with'],{'ref':'${{ github.sha }}','persist-credentials':'false'})
    def test_acceptance_tests_are_not_bypassed(self):
        steps=self.doc['jobs']['collect']['steps']
        test_step=next(s for s in steps if s.get('name')=='Test acceptance classification before publication')
        self.assertIn('suite.countTestCases()<15',test_step['run'])
        self.assertIn('result.wasSuccessful() and not result.skipped',test_step['run'])
        self.assertNotIn('continue-on-error',test_step)

if __name__=='__main__': unittest.main()
