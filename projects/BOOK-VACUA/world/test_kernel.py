"""World kernel tests. Deterministic given fixed seeds."""
import unittest
from world.kernel import (DivineAuthority, Event, KernelError, Presence,
                          Probability, WorldState, odds_for_elapsed)
from world.operations import (advance, boot_world, comfort, divine_check,
                              feasible_actions, propose_event, register_presence,
                              review, sample, set_divine_authority, snapshot)
from world.fields import LENS_FIELDS, all_lens_reviews, review_event_fields


def prob(v=0.5, basis="fiction-calibrated", interval="per-day", source=""):
    return Probability(value=v, basis=basis, interval=interval, source=source)


class KernelTests(unittest.TestCase):
    def setUp(self):
        self.w = boot_world(branch="main", anchor="A1")
        self.w.set_fact("vacua_location", "restaurant")
        register_presence(self.w, id="vacua", kind="person",
                          limits=["cannot_fight"], goals=["survive"],
                          comfort={"physical": "tired", "emotional": "unknown"})
        register_presence(self.w, id="rhoric", kind="animal_tiger",
                          goals=["rest"], comfort={"physical": "unknown"})

    def test_probability_basis_validation(self):
        with self.assertRaises(KernelError):
            Probability(value=0.5, basis="guessed", interval="per-day")
        with self.assertRaises(KernelError):
            Probability(value=0.5, basis="unknown", interval="per-day")
        with self.assertRaises(KernelError):
            Probability(value=1.5, basis="exploratory", interval="per-day")
        with self.assertRaises(KernelError):
            Probability(value=0.5, basis="exploratory", interval="")

    def test_duplicate_presence_rejected(self):
        with self.assertRaises(KernelError):
            register_presence(self.w, id="vacua", kind="person")

    def test_event_eligibility_missing_prerequisite(self):
        e = propose_event(self.w, event_id="e1", kind="encounter", description="x",
                          prerequisites=["fact_not_set"], probability=prob())
        r = review(self.w, e)
        self.assertFalse(r["eligible"])
        self.assertIn("missing prerequisite fact: fact_not_set", r["reasons"])

    def test_event_eligibility_prohibition(self):
        self.w.set_fact("is_captive", "true")
        e = propose_event(self.w, event_id="e2", kind="ordinary", description="x",
                          prohibitions=["is_captive"], probability=prob())
        r = review(self.w, e)
        self.assertFalse(r["eligible"])

    def test_event_eligibility_no_probability(self):
        e = propose_event(self.w, event_id="e3", kind="ordinary", description="x")
        r = review(self.w, e)
        self.assertFalse(r["eligible"])
        self.assertTrue(any("no probability" in x for x in r["reasons"]))

    def test_branch_mismatch_rejected(self):
        e = propose_event(self.w, event_id="e4", kind="ordinary", description="x",
                          branch="alt", probability=prob())
        r = review(self.w, e)
        self.assertFalse(r["eligible"])

    def test_anchor_mismatch_rejected(self):
        e = propose_event(self.w, event_id="e10", kind="ordinary", description="x",
                          anchor="A2", probability=prob())
        r = review(self.w, e)
        self.assertFalse(r["eligible"])
        self.assertIn("anchor mismatch: A2 != A1", r["reasons"])

    def test_unanchored_event_rejected_when_state_has_anchor(self):
        e = propose_event(self.w, event_id="e11", kind="ordinary", description="x",
                          probability=prob())
        r = review(self.w, e)
        self.assertFalse(r["eligible"])
        self.assertIn("event has no anchor; state anchor is A1", r["reasons"])

    def test_matching_anchor_is_eligible(self):
        e = propose_event(self.w, event_id="e12", kind="ordinary", description="x",
                          anchor="A1", probability=prob())
        self.assertTrue(review(self.w, e)["eligible"])

    def test_state_without_anchor_accepts_unanchored_event(self):
        w = boot_world(branch="main")
        e = propose_event(w, event_id="e13", kind="ordinary", description="x",
                          probability=prob())
        self.assertTrue(review(w, e)["eligible"])

    def test_duplicate_event_replay_protection(self):
        e = propose_event(self.w, event_id="e5", kind="ordinary", description="x",
                          anchor="A1", probability=prob(1.0))
        r1 = sample(self.w, e, seed=42)
        self.assertEqual(r1["outcome"], "OCCURRED")
        r2 = sample(self.w, e, seed=42)
        self.assertEqual(r2["outcome"], "ALREADY_SEEN")

    def test_seeded_sampling_deterministic(self):
        e = propose_event(self.w, event_id="e6", kind="ordinary", description="x",
                          anchor="A1", probability=prob(0.5))
        a = sample(self.w, e, seed=42)
        self.assertEqual(a["roll"], 0.47530494659726563)
        self.assertEqual(a["outcome"], "OCCURRED")

    def test_immediate_and_delayed_effects(self):
        e = propose_event(self.w, event_id="e7", kind="discovery", description="x",
                          anchor="A1", probability=prob(1.0),
                          effects_immediate={"door_found": "true"},
                          effects_delayed={"door_open": (3, "true")})
        sample(self.w, e, seed=1)
        self.assertEqual(self.w.facts["door_found"], "true")
        self.assertNotIn("door_open", self.w.facts)
        fired = advance(self.w, ticks=3)
        self.assertEqual(self.w.facts["door_open"], "true")
        self.assertEqual(len(fired), 1)

    def test_knowledge_delivery_reaches_named_presences_only(self):
        self.w.set_fact("cult_name", "Ity")
        e = propose_event(self.w, event_id="e8", kind="news", description="x",
                          anchor="A1", probability=prob(1.0), knowledge_deliveries=["cult_name"],
                          knowledge_targets=["vacua"])
        self.assertTrue(review(self.w, e)["eligible"])
        sample(self.w, e, seed=2)
        self.assertIn("cult_name", self.w.presences["vacua"].knowledge)
        self.assertNotIn("cult_name", self.w.presences["rhoric"].knowledge)

    def test_knowledge_delivery_without_targets_teaches_nobody(self):
        self.w.set_fact("cult_name", "Ity")
        e = propose_event(self.w, event_id="e18", kind="news", description="x",
                          anchor="A1", probability=prob(1.0), knowledge_deliveries=["cult_name"])
        out = sample(self.w, e, seed=3)
        self.assertEqual(out["outcome"], "OCCURRED")
        self.assertEqual(self.w.presences["vacua"].knowledge, {})
        self.assertEqual(self.w.presences["rhoric"].knowledge, {})

    def test_unknown_knowledge_target_blocks_before_chance(self):
        self.w.set_fact("cult_name", "Ity")
        e = propose_event(self.w, event_id="e19", kind="news", description="x",
                          anchor="A1", probability=prob(1.0), knowledge_deliveries=["cult_name"],
                          knowledge_targets=["ghost"])
        r = review(self.w, e)
        self.assertFalse(r["eligible"])
        self.assertIn("knowledge target is not a presence: ghost", r["reasons"])
        self.assertEqual(sample(self.w, e, seed=4)["outcome"], "INELIGIBLE")

    def test_unknown_knowledge_fact_blocks_before_chance(self):
        e = propose_event(self.w, event_id="e20", kind="news", description="x",
                          anchor="A1", probability=prob(1.0), knowledge_deliveries=["unset_fact"],
                          knowledge_targets=["vacua"])
        r = review(self.w, e)
        self.assertFalse(r["eligible"])
        self.assertIn("knowledge delivery names unknown fact: unset_fact", r["reasons"])

    def test_knowledge_targets_without_deliveries_blocked(self):
        e = propose_event(self.w, event_id="e21", kind="news", description="x",
                          anchor="A1", probability=prob(1.0), knowledge_targets=["vacua"])
        r = review(self.w, e)
        self.assertFalse(r["eligible"])
        self.assertIn("knowledge targets given but no knowledge deliveries", r["reasons"])

    def test_feasible_options_filtering(self):
        opts = [
            {"id": "fight", "requires": ["can_fight"]},
            {"id": "hide", "requires": []},
            {"id": "leave", "requires": ["door_found"]},
        ]
        got = feasible_actions(self.w, "vacua", opts)
        self.assertEqual([o["id"] for o in got], ["hide"])

    def test_dead_presence_no_options(self):
        self.w.presences["vacua"].alive = False
        self.assertEqual(feasible_actions(self.w, "vacua", [{"id": "x", "requires": []}]), [])

    def test_comfort_unknown_preserved(self):
        c = comfort(self.w, "rhoric")
        self.assertEqual(c["physical"], "unknown")

    def test_divine_authority_none_stage_denies(self):
        r = divine_check(self.w, "spiritual_crossing", "restaurant")
        self.assertFalse(r["allowed"])
        self.assertIn("pre-divinity", r["reason"])

    def test_divine_authority_requires_law_and_jurisdiction(self):
        set_divine_authority(self.w, stage="sustained-jurisdiction",
                             laws=["spiritual_crossing"], jurisdiction="restaurant", active=True)
        ok = divine_check(self.w, "spiritual_crossing", "restaurant")
        self.assertTrue(ok["allowed"])
        bad = divine_check(self.w, "spiritual_crossing", "elsewhere")
        self.assertFalse(bad["allowed"])
        bad2 = divine_check(self.w, "mind_reading", "restaurant")
        self.assertFalse(bad2["allowed"])

    def test_divine_event_requires_controlled_law_and_jurisdiction(self):
        set_divine_authority(self.w, stage="sustained-jurisdiction",
                             laws=["spiritual_crossing"], jurisdiction="restaurant", active=True)
        ok = propose_event(self.w, event_id="e14", kind="divine", description="x",
                           anchor="A1", law="spiritual_crossing", jurisdiction="restaurant",
                           probability=prob(1.0))
        self.assertTrue(review(self.w, ok)["eligible"])
        wrong_law = propose_event(self.w, event_id="e15", kind="divine", description="x",
                                  anchor="A1", law="mind_reading", jurisdiction="restaurant",
                                  probability=prob(1.0))
        r = review(self.w, wrong_law)
        self.assertFalse(r["eligible"])
        self.assertIn("law not controlled: mind_reading", " ".join(r["reasons"]))
        elsewhere = propose_event(self.w, event_id="e16", kind="divine", description="x",
                                  anchor="A1", law="spiritual_crossing", jurisdiction="elsewhere",
                                  probability=prob(1.0))
        r2 = review(self.w, elsewhere)
        self.assertFalse(r2["eligible"])
        self.assertIn("outside jurisdiction: elsewhere", " ".join(r2["reasons"]))

    def test_divine_event_without_declared_law_rejected(self):
        set_divine_authority(self.w, stage="recognition", laws=["life"],
                             jurisdiction="hilt", active=True)
        e = propose_event(self.w, event_id="e17", kind="divine", description="x",
                          probability=prob(1.0))
        r = review(self.w, e)
        self.assertFalse(r["eligible"])
        self.assertIn("divine event not authorized", " ".join(r["reasons"]))

    def test_divine_event_blocked_without_authority(self):
        e = propose_event(self.w, event_id="e9", kind="divine", description="x",
                          probability=prob(1.0))
        r = review(self.w, e)
        self.assertFalse(r["eligible"])

    def test_snapshot_is_read_only(self):
        s = snapshot(self.w)
        self.assertEqual(s["tick"], 0)
        self.assertEqual(s["presences"]["vacua"]["kind"], "person")
        s["facts"]["tamper"] = "x"
        self.assertNotIn("tamper", self.w.facts)


class IntervalTests(unittest.TestCase):
    """A per-interval value must cover the whole advanced window, once."""

    def p(self, value=0.5, interval="per-day"):
        return prob(v=value, interval=interval)

    def test_no_elapsed_keeps_stored_odds(self):
        self.assertEqual(odds_for_elapsed(self.p()), 0.5)

    def test_per_day_scales_with_days(self):
        self.assertAlmostEqual(odds_for_elapsed(self.p(), 2), 0.75)
        self.assertAlmostEqual(odds_for_elapsed(self.p(), 0.5), 1 - 0.5 ** 0.5)

    def test_per_hour_scales_with_hours(self):
        self.assertAlmostEqual(odds_for_elapsed(self.p(0.5, "per-hour"), 1), 1 - 0.5 ** 24)

    def test_per_encounter_does_not_scale(self):
        self.assertEqual(odds_for_elapsed(self.p(0.3, "per-encounter"), 5), 0.3)

    def test_negative_elapsed_blocked(self):
        with self.assertRaises(KernelError):
            odds_for_elapsed(self.p(), -1)

    def test_sample_uses_the_elapsed_window(self):
        w = boot_world(branch="main", anchor="A1")
        e = propose_event(w, event_id="e30", kind="quiet", description="x", anchor="A1",
                          probability=prob(0.5))
        out = sample(w, e, seed=42, elapsed_days=2)
        self.assertAlmostEqual(out["odds"], 0.75)
        self.assertEqual(out["outcome"], "OCCURRED")

    def test_sample_without_elapsed_is_unchanged(self):
        w = boot_world(branch="main", anchor="A1")
        e = propose_event(w, event_id="e6", kind="quiet", description="x", anchor="A1",
                          probability=prob(0.5))
        out = sample(w, e, seed=42)
        self.assertIsNone(out["elapsed_days"])
        self.assertEqual(out["odds"], 0.5)
        self.assertEqual(out["roll"], 0.47530494659726563)


class FieldTests(unittest.TestCase):
    def test_exactly_25_lenses(self):
        self.assertEqual(len(LENS_FIELDS), 25)

    def test_lens_review_pass_and_fail(self):
        good = {"species_or_kind": "tiger", "habitat": "forest", "behavior": "resting"}
        self.assertTrue(review_event_fields("biology_ecology", good)["pass"])
        bad = {"species_or_kind": "tiger"}
        self.assertFalse(review_event_fields("biology_ecology", bad)["pass"])
        self.assertIn("habitat", review_event_fields("biology_ecology", bad)["missing"])

    def test_unknown_lens_fails(self):
        r = review_event_fields("not_a_lens", {})
        self.assertFalse(r["pass"])

    def test_all_lens_reviews_shape(self):
        out = all_lens_reviews({})
        self.assertEqual(len(out), 25)
        self.assertTrue(all(set(x) == {"lens", "pass", "missing"} for x in out))


if __name__ == "__main__":
    unittest.main()
