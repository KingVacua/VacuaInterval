import json, os, unittest

PATH = os.path.join(os.path.dirname(__file__), "examples", "token_council_docket.json")
ATTRS = {"source_support", "low_invention", "character_reveal", "visual_strength", "readability", "intrigue"}

class TokenDocketShape(unittest.TestCase):
    """Shape check only; scoring lives in world.council (separate PR)."""
    def setUp(self):
        with open(PATH, encoding="utf-8") as fh:
            self.qs = json.load(fh)["questions"]
    def test_options_are_complete(self):
        for q in self.qs:
            self.assertGreaterEqual(len(q["options"]), 2)
            ids = [o["option_id"] for o in q["options"]]
            self.assertEqual(len(ids), len(set(ids)))
            for o in q["options"]:
                self.assertEqual(set(o["attributes"]), ATTRS)
                for v in o["attributes"].values(): self.assertTrue(0.0 <= v <= 1.0)
                self.assertTrue(o["source_refs"])
    def test_no_lock_language_in_options(self):
        text = json.dumps(self.qs)
        self.assertNotIn("LOCKED", text); self.assertNotIn("RETIRED", text)

if __name__ == "__main__": unittest.main()
