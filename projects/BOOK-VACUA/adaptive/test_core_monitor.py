import copy
import unittest
from core_monitor import observe
A = "main:projects/BOOK-VACUA/WORKING-BIBLE.md"
B = "main:contexts/BOOK-VACUA/scenes/a.md"
C = "main:contexts/BOOK-VACUA/characters/a.md"
def snapshot(rows):
    return {"schema_version":1,"project_id":"BOOK-VACUA","kind":"FILE_REVISION_METADATA",
            "source_commits":{"main":"a"*40},"manifest":[
                {"source_id":sid,"selected_content_blob_sha":rev*40} for sid,rev in rows]}
class MonitorTests(unittest.TestCase):
    def test_first_observation_no_invented_history(self):
        r=observe(None,snapshot([(A,"a")]))
        self.assertEqual(r["changes"],[])
        self.assertEqual(r["observation_kind"],"FIRST_OBSERVATION")
    def test_pending_cannot_advance(self):
        r=observe(None,snapshot([]))
        self.assertFalse(r["baseline_advance_permitted"])
        self.assertIsNone(r["baseline_candidate_digest"])
    def test_passed_candidate_not_persisted(self):
        r=observe(None,snapshot([]),tests_passed=True)
        self.assertTrue(r["baseline_advance_permitted"])
        self.assertFalse(r["baseline_persisted"])
        self.assertFalse(r["live_head_verified"])
    def test_add_change_remove(self):
        r=observe(snapshot([(A,"a"),(B,"b")]),snapshot([(A,"b"),(C,"c")]))
        self.assertEqual({x["event"] for x in r["changes"]},{"ADDED","CHANGED","REMOVED"})
    def test_transitive_and_cyclic_invalidation(self):
        old=snapshot([(A,"a"),(B,"a"),(C,"a")]);new=snapshot([(A,"b"),(B,"a"),(C,"a")])
        r=observe(old,new,{B:[A],C:[B],A:[C]})
        self.assertEqual(set(r["reassessment_required"]),{A,B,C})
    def test_unrelated_retained(self):
        r=observe(snapshot([(A,"a"),(B,"a")]),snapshot([(A,"b"),(B,"a")]))
        self.assertEqual(r["reassessment_required"],[A])
    def test_replay_identifiers_stable(self):
        old=snapshot([(A,"a")]);new=snapshot([(A,"b")])
        self.assertEqual(observe(old,new),observe(old,new))
    def test_missing_baseline_requires_recovery(self):
        with self.assertRaises(ValueError):observe(None,snapshot([]),baseline_missing=True)
    def test_cross_project_denied(self):
        with self.assertRaises(PermissionError):observe(None,snapshot([("main:contexts/OTHER/a.md","a")]))
    def test_traversal_denied(self):
        with self.assertRaises(ValueError):observe(None,snapshot([("main:contexts/BOOK-VACUA/../OTHER/a.md","a")]))
    def test_duplicate_denied(self):
        with self.assertRaises(ValueError):observe(None,snapshot([(A,"a"),(A,"b")]))
    def test_future_schema_review_required(self):
        s=snapshot([]);s["schema_version"]=2
        with self.assertRaises(ValueError):observe(None,s)
    def test_unsupported_projection_kind_denied(self):
        s=snapshot([]);s["kind"]="PROJECTED_CONTENT"
        with self.assertRaises(ValueError):observe(None,s)
    def test_invalid_commit_denied(self):
        s=snapshot([]);s["source_commits"]["main"]="latest"
        with self.assertRaises(ValueError):observe(None,s)
    def test_graph_unknown_source_denied(self):
        with self.assertRaises(ValueError):observe(None,snapshot([(A,"a")]),{A:[B]})
    def test_input_not_mutated(self):
        s=snapshot([(A,"a")]);saved=copy.deepcopy(s)
        r=observe(None,s,tests_passed=True)
        self.assertEqual(s,saved)
        self.assertFalse(r["canon_modified"]);self.assertFalse(r["external_effect"])
    def test_source_limit(self):
        s=snapshot([(f"main:contexts/BOOK-VACUA/scenes/{i}.md","a") for i in range(501)])
        with self.assertRaises(ValueError):observe(None,s)
    def test_edge_limit(self):
        with self.assertRaises(ValueError):observe(None,snapshot([(A,"a")]),{A:[A]*2001})
if __name__=="__main__":unittest.main()
