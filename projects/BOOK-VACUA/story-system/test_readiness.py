import copy
import unittest
from readiness import GATES, blob_sha, evaluate

def fixture():
    source = "SYNTHETIC TEST: An event was observed. A question is asked."
    sha = blob_sha(source)
    ref = {"source_id": "fixture", "blob_sha": sha, "start": 0, "end": len(source), "quote": source}
    return {"project_id": "BOOK-VACUA", "prior_event_status": "ESTABLISHED_IN_SELECTED_DRAFT",
        "sources": {"fixture": {"content": source, "blob_sha": sha}},
        "gates": {g: {"state": "PASS", "reviewed": True, "reason": "Synthetic fixture, not story evidence", "evidence": [copy.deepcopy(ref)]} for g in GATES},
        "risk": {"reviewed": True, "reason": "Synthetic assessment only"},
        "timeline": [{"id": "notice", "anchor": "test-clock", "offset_hours": 0, "after": []}]}

class Tests(unittest.TestCase):
    def setUp(self): self.x = fixture()
    def check(self): return evaluate(self.x)
    def blocked(self): self.assertEqual(self.check()["status"], "NOT_READY")
    def test_ready(self): self.assertEqual(self.check()["status"], "READY")
    def test_conditional(self):
        self.x["interpretation_uncertainty"] = "Cause unknown"
        self.assertEqual(self.check()["status"], "CONDITIONAL")
    def test_missing_gates(self):
        for g in GATES:
            x = fixture(); del x["gates"][g]
            self.assertEqual(evaluate(x)["status"], "NOT_READY")
    def test_proposed_occurrence(self): self.x["prior_event_status"] = "PROPOSED"; self.blocked()
    def test_scope(self): self.x["project_id"] = "OTHER"; self.blocked()
    def test_modified_source(self): self.x["sources"]["fixture"]["content"] += "changed"; self.blocked()
    def test_stale_reference(self): self.x["gates"]["motive"]["evidence"][0]["blob_sha"] = "old"; self.blocked()
    def test_false_quote(self): self.x["gates"]["motive"]["evidence"][0]["quote"] = "invented"; self.blocked()
    def test_bad_offset(self): self.x["gates"]["motive"]["evidence"][0]["start"] = True; self.blocked()
    def test_unknown_gate(self): self.x["gates"]["motive"]["state"] = "UNKNOWN"; self.blocked()
    def test_unreviewed(self): self.x["gates"]["motive"]["reviewed"] = False; self.blocked()
    def test_risk(self): self.x["risk"] = {}; self.blocked()
    def test_missing_parent(self): self.x["timeline"][0]["after"] = ["missing"]; self.blocked()
    def test_cycle(self): self.x["timeline"][0]["after"] = ["notice"]; self.blocked()
    def test_wrong_order(self):
        self.x["timeline"].append({"id": "child", "anchor": "test-clock", "offset_hours": -1, "after": ["notice"]})
        self.blocked()
    def test_separate_clocks(self):
        self.x["timeline"].append({"id": "child", "anchor": "different-clock", "offset_hours": -1, "after": ["notice"]})
        self.assertEqual(self.check()["status"], "READY")
    def test_nan(self): self.x["timeline"][0]["offset_hours"] = float("nan"); self.blocked()
    def test_unknown_time_not_invented(self):
        self.x["timeline"][0]["offset_hours"] = None
        self.assertTrue(self.check()["warnings"])
    def test_deterministic(self): self.assertEqual(self.check(), self.check())
    def test_no_mutation(self):
        before = copy.deepcopy(self.x); r = self.check()
        self.assertEqual(before, self.x); self.assertFalse(r["canon_approved"]); self.assertFalse(r["story_mutated"])
    def test_nonobject(self): self.assertEqual(evaluate(None)["status"], "NOT_READY")
    def test_assistance(self):
        del self.x["gates"]["motive"]
        self.assertTrue(any(g["area"] == "motive" and g["assistance"] for g in self.check()["gaps"]))

if __name__ == "__main__": unittest.main()
