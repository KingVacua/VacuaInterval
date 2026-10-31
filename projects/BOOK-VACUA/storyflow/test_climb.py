"""Climb engine regression tests.

Run:  python projects/BOOK-VACUA/storyflow/test_climb.py
"""
import importlib.util
import sys
import unittest
from pathlib import Path

PKG = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "storyflow", PKG / "__init__.py", submodule_search_locations=[str(PKG)])
storyflow = importlib.util.module_from_spec(_spec)
sys.modules["storyflow"] = storyflow
_spec.loader.exec_module(storyflow)

from storyflow.climb import (  # noqa: E402
    ClimbTracker, Family, analyze_ledger, seed_families,
)
from storyflow.ledger import Ledger  # noqa: E402
from storyflow.drivers import LocalFS  # noqa: E402


def fam(**kw):
    d = {"name": "cold", "terms": {"snow": 1.0}, "base": 0.5, "growth": 2.0,
         "persistence": 0.5, "hysteresis": 0.5, "min_scenes": 3}
    d.update(kw)
    return Family(**d)


class TestScoring(unittest.TestCase):
    def test_weighted_usage_damped_by_length(self):
        t = ClimbTracker([fam(terms={"snow": 2.0})])
        # 4 hits of weight 2 in a 4-word scene: 8 / sqrt(4) = 4.0
        self.assertEqual(t.score("snow snow snow snow")["cold"], 4.0)
        # same 4 hits spread across a 100-word scene: 8 / 10 = 0.8
        long_scene = "snow snow snow snow " + "word " *96
        self.assertAlmostEqual(t.score(long_scene)["cold"], 0.8)

    def test_plural_forms_match(self):
        t = ClimbTracker([fam(terms={"grip": 1.0})])
        self.assertAlmostEqual(t.score("grips")["cold"], 1.0)
        self.assertAlmostEqual(t.score("grips the rail")["cold"], 1.0 / (3 ** 0.5))

    def test_seed_families_are_editable_config(self):
        families = seed_families()
        self.assertTrue(all(isinstance(f, Family) for f in families))
        self.assertIn("cold", {f.name for f in families})


class TestClimb(unittest.TestCase):
    def test_climb_fires_per_rung(self):
        t = ClimbTracker([fam()])
        events = t.update("bov-1", "snow snow snow snow")  # R=2.0 -> level 2
        climbs = [e for e in events if e.kind == "CLIMB"]
        self.assertEqual([(e.from_level, e.to_level) for e in climbs], [(0, 1), (1, 2)])
        self.assertEqual(t.status()["cold"]["level"], 2)

    def test_steady_level_does_not_retrigger(self):
        t = ClimbTracker([fam()])
        t.update("bov-1", "snow snow snow snow")           # level 2, R=2.0
        events = t.update("bov-2", "snow snow")            # S=1.0, R=2.0 -> hold
        self.assertEqual([e.kind for e in events], [])
        self.assertEqual(t.status()["cold"]["level"], 2)

    def test_release_requires_hysteresis(self):
        t = ClimbTracker([fam()])
        t.update("bov-1", "snow snow snow snow")           # level 2, R=2.0
        quiet = t.update("bov-2", "the hall was warm")      # R=1.0: hold (>= 1.0)
        self.assertEqual(quiet, [])
        release = t.update("bov-3", "the hall was warm")    # R=0.5: step down
        self.assertEqual([e.kind for e in release], ["RELEASE"])
        self.assertEqual(release[0].to_level, 1)
        self.assertEqual(t.status()["cold"]["level"], 1)

    def test_payoff_ready_once(self):
        t = ClimbTracker([fam(min_scenes=3)])
        for i in range(3):
            events = t.update(f"bov-{i}", "snow snow snow snow snow snow snow snow snow")
        payoffs = [e for e in events if e.kind == "PAYOFF_READY"]
        self.assertEqual(len(payoffs), 1)
        self.assertEqual(t.status()["cold"]["payoff"], True)

    def test_max_level_is_capped(self):
        t = ClimbTracker([fam()])
        t.update("bov-1", " ".join(["snow"] * 400))         # absurd density
        self.assertLessEqual(t.status()["cold"]["level"], 4)


class TestLedgerAnalysis(unittest.TestCase):
    def test_analyze_ledger_replays_in_order(self):
        driver = LocalFS("/tmp" if False else ".")  # ledger built in memory
        ledger = Ledger(driver)
        for i, text in enumerate([
            "Helena watches the snow fall past the window.",
            "Snow on the road. Snow in the yard.",
            "The mill is warm; the storm outside is snow.",
        ]):
            sar_id = f"000000000000{i}-x"
            ledger.append(__import__("storyflow.sar", fromlist=["SAR"]).SAR(
                sar_id=sar_id, session_id="s", base_ledger_rev="0", kind="event",
                entities=["helena"], content=text, user_approved=True))
        tracker = ClimbTracker([fam(base=0.1)])
        report = analyze_ledger(ledger, tracker)
        self.assertEqual(report["scenes"], 3)
        self.assertTrue(any(e["kind"] == "CLIMB" for e in report["events"]))
        self.assertEqual(report["status"]["cold"]["scenes"], 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
