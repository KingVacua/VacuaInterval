import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
spec = importlib.util.spec_from_file_location('setup_tool', Path(__file__).with_name('setup_tool.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

def environment():
    return {'name': m.ENVIRONMENT, 'protection_rules': [
        {'type': 'required_reviewers', 'prevent_self_review': True, 'reviewers': [{'type': 'User', 'reviewer': {'id': 17}}]}],
        'deployment_branch_policy': {'custom_branch_policies': True, 'protected_branches': False}}

def policies():
    return {'total_count': 1, 'branch_policies': [{'name': 'main', 'type': 'branch'}]}

class SetupTests(unittest.TestCase):
    def test_good_protections(self):
        self.assertEqual(m.check_protections(environment(), policies(), 'main')['reviewer_rule'], 'PASS')
    def test_missing_reviewers(self):
        e = environment(); e['protection_rules'] = []
        with self.assertRaises(m.SetupError): m.check_protections(e, policies(), 'main')
    def test_self_review(self):
        e = environment(); e['protection_rules'][0]['prevent_self_review'] = False
        with self.assertRaises(m.SetupError): m.check_protections(e, policies(), 'main')
    def test_wrong_environment(self):
        e = environment(); e['name'] = 'production'
        with self.assertRaises(m.SetupError): m.check_protections(e, policies(), 'main')
    def test_wildcard(self):
        p = policies(); p['branch_policies'][0]['name'] = '*'
        with self.assertRaises(m.SetupError): m.check_protections(environment(), p, 'main')
    def test_tag(self):
        p = policies(); p['branch_policies'][0]['type'] = 'tag'
        with self.assertRaises(m.SetupError): m.check_protections(environment(), p, 'main')
    def test_extra_branch(self):
        p = policies(); p['branch_policies'].append({'name': 'other', 'type': 'branch'})
        with self.assertRaises(m.SetupError): m.check_protections(environment(), p, 'main')
    def test_bypass_not_claimed_verified(self):
        self.assertEqual(m.check_protections(environment(), policies(), 'main')['administrator_bypass'], 'MANUAL_VERIFICATION_REQUIRED')
    def test_valid_url(self):
        self.assertEqual(m.validate_database_url('postgresql://auditor:synthetic@db.example/test'), 'postgresql://auditor:synthetic@db.example/test')
    def test_invalid_urls(self):
        for value in ('', 'https://db.example/test', 'postgresql://db.example/test', 'postgresql://a:p@host:bad/db', 'a\nb'):
            with self.subTest(value=value), self.assertRaises(m.SetupError): m.validate_database_url(value)
    def test_metadata_filters_values(self):
        self.assertEqual(m.safe_secret_metadata({'name': 'S', 'value': 'SENTINEL'}), {'name': 'S'})
    @patch.object(m, 'guard', return_value=('main', {}))
    def test_preview_no_write(self, guard):
        gh = Mock(); result = m.set_secret(gh, 'postgresql://a:SENTINEL@host/db')
        self.assertEqual(result['outcome'], 'DRY_RUN'); gh.run.assert_not_called()
        self.assertNotIn('SENTINEL', json.dumps(result))
    @patch.object(m, 'guard', return_value=('main', {}))
    def test_stdin_not_arguments(self, guard):
        gh = Mock(); gh.api.return_value = {'name': m.SECRET}
        result = m.set_secret(gh, 'postgresql://a:SENTINEL@host/db', True)
        arguments, value = gh.run.call_args.args
        self.assertNotIn('SENTINEL', ' '.join(arguments)); self.assertIn('SENTINEL', value)
        self.assertNotIn('SENTINEL', json.dumps(result))
    @patch.object(m, 'guard', return_value=('main', {}))
    def test_uncertain_write(self, guard):
        gh = Mock(); gh.api.side_effect = m.SetupError('denied')
        with self.assertRaisesRegex(m.SetupError, 'submitted but metadata verification failed'):
            m.set_secret(gh, 'postgresql://a:p@host/db', True)
    def test_task_allowlist(self):
        with self.assertRaises(m.SetupError): m.run_task(Mock(), 'deploy-production', True)
    @patch.object(m, 'default_branch', return_value='main')
    def test_task_preview(self, branch):
        gh = Mock(); self.assertEqual(m.run_task(gh, 'test')['outcome'], 'DRY_RUN'); gh.api.assert_not_called()
    @patch.object(m, 'default_branch', return_value='main')
    def test_submission_not_completion(self, branch):
        gh = Mock(); self.assertEqual(m.run_task(gh, 'test', True)['outcome'], 'REQUEST_SUBMITTED')
        self.assertEqual(gh.api.call_args.args[1:], ('POST', {'ref': 'main'}))
    @patch('subprocess.run')
    def test_error_redaction(self, run):
        run.return_value = subprocess.CompletedProcess([], 1, '', 'TOPSECRET')
        with self.assertRaises(m.SetupError) as e: m.Gh().run(['api', 'x'])
        self.assertNotIn('TOPSECRET', str(e.exception))
    def test_api_scope(self):
        with self.assertRaises(m.SetupError): m.Gh().api('repos/other/project')
    def test_atomic_report(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'report.json'; m.write_report(p, {'outcome': 'PASS'})
            self.assertEqual(json.loads(p.read_text()), {'outcome': 'PASS'})
            self.assertEqual(len(list(Path(d).iterdir())), 1)
if __name__ == '__main__': unittest.main()
