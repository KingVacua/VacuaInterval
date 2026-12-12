"""Tests for the doc guard: it must catch a dropped section, not noise."""
import unittest

from world.doc_guard import compare, headings


class DocGuardTests(unittest.TestCase):
    OLD = "# Title\n\n## What it does\n- a\n- b\n\n## Limits\n- x\n"
    NEW = "# Title\n\n## What it does\n- a\n- b\n\n## Limits\n- x\n- y\n"

    def test_headings_in_order(self):
        self.assertEqual(headings(self.OLD), ["# Title", "## What it does", "## Limits"])

    def test_same_shape_passes(self):
        self.assertTrue(compare(self.OLD, self.NEW)["ok"])

    def test_dropped_section_warns(self):
        short = "# Title\n\n## What it does\n- a\n"
        r = compare(self.OLD, short)
        self.assertFalse(r["ok"])
        self.assertIn("## Limits", r["dropped_headings"])

    def test_heavy_shrink_warns(self):
        r = compare(self.OLD * 20, self.OLD)
        self.assertFalse(r["ok"])
        self.assertLess(r["ratio"], 0.6)
        self.assertTrue(any("of its previous size" in w for w in r["warnings"]))

    def test_growth_passes(self):
        r = compare(self.NEW, self.NEW + "\n## New section\n- z\n")
        self.assertTrue(r["ok"])
        self.assertGreater(r["ratio"], 1.0)

    def test_empty_old_document_passes(self):
        self.assertTrue(compare("", "# First draft\n")["ok"])


if __name__ == "__main__":
    unittest.main()
