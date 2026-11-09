import json
from pathlib import Path
import tempfile
import unittest
from diagnose import diagnose, safe

class DiagnosisTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.ok=dict(checkout='success',prepare='success',dependencies='success',preflight='success')
    def write(self,name,data): (self.root/name).write_text(json.dumps(data))
    def report(self,lane='freshness',status='PASS',tests=None,stages=None):
        self.write('report.json',dict(schema_version=1,lane=lane,status=status,tests=tests or dict(status='PASS',cases=[]),stages=stages or {}))
    def test_invalid_lane(self): self.assertEqual(diagnose(self.root,'other',self.ok),'INVALID_LANE')
    def test_checkout_failure(self):
        self.ok['checkout']='failure';self.assertEqual(diagnose(self.root,'regression',self.ok),'CHECKOUT_NOT_SUCCESSFUL')
    def test_prepare_failure(self):
        self.ok['prepare']='failure';self.assertEqual(diagnose(self.root,'regression',self.ok),'PREPARE_NOT_SUCCESSFUL')
    def test_dependency_failure(self):
        self.ok['dependencies']='failure';self.assertEqual(diagnose(self.root,'security',self.ok),'SECURITY_PARSER_INSTALL_NOT_SUCCESSFUL')
    def test_preflight_name_not_raw_trace(self):
        self.ok['preflight']='failure'
        (self.root/'preflight.log').write_text('ERROR: test_archive_identity (test_history.HistoryTests.test_archive_identity)\nTOPSECRET')
        self.assertEqual(diagnose(self.root,'security',self.ok),'REPORTING_PREFLIGHT:test_archive_identity')
    def test_preflight_without_log(self):
        self.ok['preflight']='failure';self.assertIn('DETAIL_UNAVAILABLE',diagnose(self.root,'security',self.ok))
    def test_missing_report(self): self.assertEqual(diagnose(self.root,'regression',self.ok),'DIAGNOSTIC_DATA_UNAVAILABLE')
    def test_import_error(self):
        self.write('report.json',dict(schema_version=1,lane='regression',status='ERROR',error='ValueError: test import failed: TOPSECRET'))
        self.assertEqual(diagnose(self.root,'regression',self.ok),'TEST_IMPORT_FAILED')
    def test_required_suite(self):
        self.write('report.json',dict(schema_version=1,lane='regression',status='ERROR',error='ValueError: required suite missing: test_storyflow'))
        self.assertEqual(diagnose(self.root,'regression',self.ok),'REQUIRED_SUITE_MISSING:test_storyflow')
    def test_wrong_identity(self):
        self.report('security');self.assertEqual(diagnose(self.root,'regression',self.ok),'REPORT_SCHEMA_INVALID')
    def test_test_failure_and_stale_checkpoint(self):
        self.report('freshness','FAIL',dict(status='FAIL',cases=[dict(status='FAIL',id='test_review_watch_integration.RegistryIntegrationTests.test_checkout_tree_freshness',detail='TOPSECRET')]),dict(tests='FAIL',review_checkpoint='FAIL'))
        self.write('freshness-evidence.json',dict(status='REASSESSMENT_REQUIRED'))
        result=diagnose(self.root,'freshness',self.ok)
        self.assertEqual(result,'TEST_NOT_PASS:test_checkout_tree_freshness;CHECKPOINT:REASSESSMENT_REQUIRED')
    def test_actual_policy_finding(self):
        self.report('security','FAIL',stages=dict(tests='PASS',workflow_scan='FAIL'))
        self.write('findings.json',dict(findings=[dict(severity='HIGH',rule='TRIGGER',file='.github/workflows/book-vacua-acceptance-evidence.yml',message='TOPSECRET')]))
        self.assertEqual(diagnose(self.root,'security',self.ok),'POLICY_HIGH:TRIGGER:book-vacua-acceptance-evidence.yml')
    def test_no_fabricated_pass(self):
        self.report('regression','INCOMPLETE');self.assertEqual(diagnose(self.root,'regression',self.ok),'LANE_NOT_PASS')
    def test_real_pass(self):
        self.report('regression');self.assertEqual(diagnose(self.root,'regression',self.ok),'LANE_PASS')
    def test_redacts_token(self): self.assertNotIn('ghp_',safe('ghp_'+'a'*30))
    def test_output_injection_removed(self): self.assertNotIn('\n',safe('name\ninjected=value'))
    def test_oversized_file(self):
        (self.root/'report.json').write_text('x'*1048577)
        self.assertEqual(diagnose(self.root,'regression',self.ok),'DIAGNOSTIC_DATA_UNAVAILABLE')

if __name__=='__main__': unittest.main()
