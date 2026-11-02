import json
from pathlib import Path
import tempfile
import unittest
from report import aggregate, compare, fingerprint, junit, load_report, redact

class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.expected=dict(tested_commit="a"*40,run_id="7",run_attempt="1")
        self.states=dict(security="success",regression="success",freshness="success")
    def report(self,lane="regression",status="PASS"):
        return dict(schema_version=1,lane=lane,status=status,**self.expected,tests=dict(tests_run=1,cases=[]))
    def populate(self):
        for lane in self.states:
            folder=self.root/lane;folder.mkdir();(folder/"report.json").write_text(json.dumps(self.report(lane)))
    def test_all_lanes_pass(self):
        self.populate();self.assertEqual(aggregate(self.root,self.expected,self.states)["status"],"PASS")
    def test_missing_lane_fails(self):self.assertEqual(aggregate(self.root,self.expected,self.states)["status"],"FAIL")
    def test_job_failure_cannot_be_hidden(self):
        self.populate();self.states["security"]="failure";self.assertEqual(aggregate(self.root,self.expected,self.states)["status"],"FAIL")
    def test_wrong_run_fails(self):
        self.populate();self.expected["run_id"]="8";self.assertEqual(aggregate(self.root,self.expected,self.states)["status"],"FAIL")
    def test_duplicate_lane_fails(self):
        self.populate();p=self.root/"duplicate";p.mkdir();(p/"report.json").write_text(json.dumps(self.report()));self.assertEqual(aggregate(self.root,self.expected,self.states)["status"],"FAIL")
    def test_incomplete_report_fails(self):
        self.populate();(self.root/"regression/report.json").write_text(json.dumps(self.report(status="INCOMPLETE")));self.assertEqual(aggregate(self.root,self.expected,self.states)["status"],"FAIL")
    def test_history_is_diagnostic(self):
        before=self.report();after=self.report();before["tests"]["cases"]=[dict(status="FAIL",fingerprint="x")]
        self.assertEqual(compare(before,after)["absent_in_current"],["x"])
    def test_incompatible_history_rejected(self):
        with self.assertRaises(ValueError):compare(self.report(),self.report("security"))
    def test_stable_fingerprint(self):
        self.assertEqual(fingerprint("id","FAIL"),fingerprint("id","FAIL"));self.assertNotEqual(fingerprint("id","FAIL"),fingerprint("id","ERROR"))
    def test_redacts_bearer(self):self.assertEqual(redact("Bearer example-token"),"Bearer [REDACTED]")
    def test_invalid_state_rejected(self):
        p=self.root/"bad.json";p.write_text(json.dumps(self.report(status="green")))
        with self.assertRaises(ValueError):load_report(p)
    def test_junit_synthetic_error(self):
        p=self.root/"junit.xml";junit(self.report(status="ERROR"),p);self.assertIn('errors="1"',p.read_text())

if __name__=="__main__":unittest.main(verbosity=2)
