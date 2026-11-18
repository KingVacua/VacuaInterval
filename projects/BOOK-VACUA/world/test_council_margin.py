"""Regression tests for the editorial narrow-margin cutoff (not confidence)."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from world.council import ATTRIBUTES, MIN_SELECTION_MARGIN, Option, Question, debate, run_docket


def option(oid, value):
    return Option(oid, oid, {a: value for a in ATTRIBUTES}, ["OPEN-test-fixture"], ["seed-" + oid])


def question(gap):
    return Question("margin-test", "OPEN fixture", ["panel-test"],
                    [option("winner", 0.5 + gap), option("runner", 0.5)])


class CouncilMarginTests(unittest.TestCase):
    def test_cutoff_is_005(self):
        self.assertEqual(MIN_SELECTION_MARGIN, 0.05)

    def test_below_at_and_above_cutoff(self):
        for gap, expected in [(0.0, "NEEDS_VACUA"), (0.0283, "NEEDS_VACUA"),
                              (0.0499, "NEEDS_VACUA"), (0.05, "WORKING_SELECTION"),
                              (0.0501, "WORKING_SELECTION")]:
            with self.subTest(gap=gap):
                card = debate(question(gap))
                self.assertEqual(card["margin"], gap)
                self.assertEqual(card["status"], expected)
                self.assertEqual(card["selection"], "winner" if gap else "runner")
                self.assertEqual(len(card["intrigue_seeds"]), 2)

    def test_no_delegation_always_escalates(self):
        for gap in [0.0283, 0.05, 0.2]:
            self.assertEqual(debate(question(gap), delegated=False)["status"], "NEEDS_VACUA")

    def test_escalated_question_does_not_unblock_panels(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "unused.json")
            with patch("world.council.load_docket", return_value=[question(0.0283)]):
                result = run_docket(path)
            self.assertEqual(result["panels_unblocked"], [])
            self.assertEqual(result["panels_with_working_choices"], [])
            self.assertEqual(result["needs_vacua"], ["margin-test"])

    def test_original_docket_keeps_five_working_choices_without_unblocking(self):
        path = os.path.join(os.path.dirname(__file__), "examples", "council_docket.json")
        result = run_docket(path)
        self.assertEqual(result["needs_vacua"], [])
        self.assertEqual(len(result["panels_with_working_choices"]), 5)
        self.assertEqual(result["panels_unblocked"], [])


if __name__ == "__main__":
    unittest.main()
