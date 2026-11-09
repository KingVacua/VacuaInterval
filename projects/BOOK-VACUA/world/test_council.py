import json, os, unittest
from world.council import Option, Question, debate, run_docket

HERE = os.path.dirname(__file__)
ATTR = dict(source_support=.5, low_invention=.5, character_reveal=.5, visual_strength=.5, readability=.5, intrigue=.5)

def opt(i, **kw):
    a = dict(ATTR); a.update(kw)
    return Option(i, i, a, ["src"], [f"seed-{i}"])

class CouncilTests(unittest.TestCase):
    def test_docket_suggests_choices_without_unblocking_panels(self):
        r = run_docket(os.path.join(HERE, "examples", "council_docket.json"))
        self.assertEqual(r["needs_vacua"], [])
        for p in ["E001-P01-N01","E001-P01-N03","E001-P02-N01","E001-P02-N02","E001-P02-N03"]:
            self.assertIn(p, r["panels_with_working_choices"])
        self.assertEqual(r["panels_unblocked"], [])
        self.assertTrue(r["requires_evidence_review"])
        for card in r["cards"]:
            self.assertEqual(card["unblocks"], [])
            self.assertEqual(card["review_gate"], "NOT_CHECKED")
            self.assertEqual(card["method"], "SUBJECTIVE_WEIGHTED_PREFERENCE")
    def test_never_locks(self):
        r = run_docket(os.path.join(HERE, "examples", "council_docket.json"))
        for c in r["cards"]:
            self.assertNotIn(c["status"], {"LOCKED","RETIRED"})
    def test_tie_escalates_to_vacua(self):
        c = debate(Question("q","p",["x"],[opt("a"),opt("b")]))
        self.assertEqual(c["status"], "NEEDS_VACUA")
    def test_no_delegation_still_ranks_but_escalates(self):
        c = debate(Question("q","p",["x"],[opt("a",intrigue=1),opt("b")]), delegated=False)
        self.assertEqual((c["selection"], c["status"]), ("a","NEEDS_VACUA"))
    def test_dissent_recorded(self):
        c = debate(Question("q","p",["x"],[opt("safe",source_support=1,low_invention=1,readability=1),opt("wild",visual_strength=1,intrigue=1,low_invention=0)]))
        self.assertEqual(c["selection"], "safe")
        self.assertTrue(any(d["prefers"]=="wild" for d in c["dissent"]))
    def test_losing_seeds_kept(self):
        c = debate(Question("q","p",["x"],[opt("a",intrigue=1),opt("b")]))
        self.assertIn({"from":"b","seed":"seed-b"}, c["intrigue_seeds"])
    def test_rejects_unsourced_or_bad_attrs(self):
        bad = Option("z","z",dict(ATTR),[])
        with self.assertRaises(ValueError): debate(Question("q","p",[],[bad,opt("a")]))
        with self.assertRaises(ValueError): debate(Question("q","p",[],[opt("a",intrigue=2),opt("b")]))
    def test_digest_deterministic(self):
        q = lambda: Question("q","p",["x"],[opt("a",intrigue=1),opt("b")])
        self.assertEqual(debate(q())["digest"], debate(q())["digest"])

if __name__ == "__main__": unittest.main()
