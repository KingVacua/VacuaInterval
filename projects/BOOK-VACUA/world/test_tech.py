import unittest
from world.tech import *

INC = {"p1": Incident("p1", "past", "x"), "f1": Incident("f1", "future", "y")}

class TechTests(unittest.TestCase):
    def test_ancient_needs_role_and_cap(self):
        with self.assertRaises(ValueError): validate(Tech("a", "ancient", 1, []), INC)
        with self.assertRaises(ValueError): validate(Tech("a", "ancient", 9, ["p1"]), INC)
        validate(Tech("a", "ancient", 1, ["p1"]), INC)
    def test_unknown_incident_and_era(self):
        with self.assertRaises(ValueError): validate(Tech("a", "ancient", 1, ["zz"]), INC)
        with self.assertRaises(ValueError): validate(Tech("a", "magic", 1, ["p1"]), INC)
    def test_never_self_locks(self):
        with self.assertRaises(ValueError): validate(Tech("a", "ancient", 1, ["p1"], status="LOCKED"), INC)
    def test_ancient_never_market_listed(self):
        self.assertFalse(market_listable(Tech("a", "ancient", 1, ["p1"])))
        self.assertTrue(market_listable(Tech("w", "emerging", 5, ["f1"])))
    def test_adoption_capped_and_monotone(self):
        c = adoption_curve(10000, 200)
        self.assertLessEqual(max(c), 200)
        self.assertEqual(c, sorted(c))
    def test_street_density_small(self):
        ts = [Tech("a", "ancient", 1, ["p1"]), Tech("w", "emerging", 150, ["f1"])]
        d = street_density(ts, 10000)
        self.assertLess(d["ancient"], 0.001); self.assertLessEqual(d["emerging"], EMERGING_ADOPTION_CAP)
    def test_role_report_open(self):
        for r in role_report([Tech("a", "ancient", 1, ["p1", "f1"])], INC): self.assertEqual(r["status"], "OPEN")

if __name__ == "__main__": unittest.main()
