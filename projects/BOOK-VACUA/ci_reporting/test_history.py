import io
import json
import unittest
import zipfile
from history import compare_window, read_report, same_scope

class HistoryTests(unittest.TestCase):
    def report(self,run="7",cases=None):
        return dict(schema_version=1,lane="regression",status="FAIL",run_id=run,run_attempt="1",tested_commit="a"*40,
                    tests=dict(cases=cases or []),stages={})
    def test_no_baseline_does_not_invent_new_failure(self):
        result=compare_window(self.report(cases=[dict(id="x",status="FAIL")]),[])
        self.assertEqual(result["new_failures"],[]);self.assertIn("x",result["unbaselined_failures"])
    def test_recurrence(self):
        result=compare_window(self.report(cases=[dict(id="x",status="FAIL")]),[self.report("6",[dict(id="x",status="FAIL")])])
        self.assertIn("x",result["recurring_failures"])
        self.assertEqual(next(x for x in result["failures"] if x["id"]=="x")["observed_failure_count"],2)
    def test_missing_test_not_repaired(self):
        result=compare_window(self.report(),[self.report("6",[dict(id="x",status="FAIL")])])
        self.assertIn("x",result["no_longer_observed"]);self.assertNotIn("x",result["observed_pass_after_failure"])
    def test_explicit_pass(self):
        result=compare_window(self.report(cases=[dict(id="x",status="PASS")]),[self.report("6",[dict(id="x",status="FAIL")])])
        self.assertIn("x",result["observed_pass_after_failure"])
    def test_stage_failure_included(self):
        r=self.report();r["stages"]={"workflow_scan":"FAIL"}
        self.assertIn("stage:workflow_scan",compare_window(r,[])["unbaselined_failures"])
    def test_unknown_breaks_streak(self):
        result=compare_window(self.report(cases=[dict(id="x",status="FAIL")]),[self.report("6"),self.report("5",[dict(id="x",status="FAIL")])])
        self.assertEqual(next(x for x in result["failures"] if x["id"]=="x")["consecutive_observed_runs"],1)
    def archive(self,name="report.json",payload=None):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr(name,json.dumps(payload or self.report()))
        return b.getvalue()
    def test_archive_identity(self):
        self.assertEqual(read_report(self.archive(),"regression",dict(id=7,run_attempt=1))["run_id"],"7")
    def test_wrong_lane_rejected(self):
        with self.assertRaises(ValueError):read_report(self.archive(),"security",dict(id=7,run_attempt=1))
    def test_traversal_rejected(self):
        with self.assertRaises(ValueError):read_report(self.archive("../report.json"),"regression",dict(id=7))
    def test_scope_separates_prs_and_forks(self):
        r=dict(id=6,event="pull_request",head_branch="feature",status="completed",head_repository=dict(id=1),pull_requests=[dict(number=6)])
        self.assertTrue(same_scope(r,"pull_request","feature",6,1,7))
        self.assertFalse(same_scope(r,"pull_request","feature",5,1,7))
        self.assertFalse(same_scope(r,"pull_request","feature",6,2,7))
    def test_invalid_case_rejected(self):
        with self.assertRaises(ValueError):compare_window(self.report(cases=[dict(id="x",status="GREEN")]),[])

if __name__=="__main__":unittest.main(verbosity=2)
