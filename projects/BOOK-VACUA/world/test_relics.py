import json, os, unittest
from world.tech import Incident, Tech, validate, market_listable

PATH = os.path.join(os.path.dirname(__file__), "examples", "relic_tally_token.json")

class TallyTokenTests(unittest.TestCase):
    def setUp(self):
        with open(PATH, encoding="utf-8") as fh:
            self.raw = json.load(fh)
        self.inc = {i["iid"]: Incident(**i) for i in self.raw["incidents"]}
        self.tech = [Tech(**t) for t in self.raw["tech"]]
    def test_validates(self):
        for t in self.tech: validate(t, self.inc)
    def test_single_ancient_copy_with_both_timelines(self):
        t = self.tech[0]
        self.assertEqual((t.era, t.copies), ("ancient", 1))
        self.assertEqual({self.inc[r].when for r in t.roles}, {"past", "future"})
    def test_never_for_sale_and_unheld(self):
        t = self.tech[0]
        self.assertFalse(market_listable(t)); self.assertEqual(t.holders, [])
    def test_everything_open(self):
        for x in list(self.inc.values()) + self.tech: self.assertEqual(x.status, "OPEN")

if __name__ == "__main__": unittest.main()
