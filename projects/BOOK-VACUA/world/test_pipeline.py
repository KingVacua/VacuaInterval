"""Holistic pipeline tests: brief -> world -> events -> packet -> SAR."""
import unittest
from world.pipeline import (PipelineError, add_presence_from_record, boot_from_brief,
                             holistic_run, interdisciplinary_review, prepare_brief,
                             produce_story_packet, propose_world_event, review_and_sample,
                             to_sar_proposal)


class PipelineTests(unittest.TestCase):
    def test_brief_validation(self):
        with self.assertRaises(PipelineError):
            prepare_brief("", ["src"])
        with self.assertRaises(PipelineError):
            prepare_brief("brief", [])
        with self.assertRaises(PipelineError):
            prepare_brief("brief", [""])
        b = prepare_brief("Vacua rests", ["src1", "src2"])
        self.assertEqual(b["sources"], ["src1", "src2"])

    def test_presence_from_record(self):
        b = prepare_brief("b", ["s"])
        w = boot_from_brief(b)
        p = add_presence_from_record(w, {"id": "vacua", "kind": "person",
                                           "limits": ["cannot_fight"], "goals": ["survive"]})
        self.assertEqual(p.id, "vacua")
        with self.assertRaises(PipelineError):
            add_presence_from_record(w, {"kind": "person"})

    def test_review_and_sample_flow(self):
        b = prepare_brief("b", ["s"])
        w = boot_from_brief(b)
        add_presence_from_record(w, {"id": "vacua", "kind": "person"})
        w.set_fact("restaurant", "open")
        ev = propose_world_event(w, event_id="ev1", kind="encounter", description="x",
                                  prerequisites=["restaurant"],
                                  probability={"value": 1.0, "basis": "fiction-calibrated",
                                               "interval": "per-day"})
        r = review_and_sample(w, ev, seed=42)
        self.assertEqual(r["stage"], "sample")
        self.assertEqual(r["outcome"], "OCCURRED")
        ev2 = propose_world_event(w, event_id="ev2", kind="encounter", description="y",
                                   prerequisites=["missing_fact"],
                                   probability={"value": 1.0, "basis": "fiction-calibrated",
                                                "interval": "per-day"})
        r2 = review_and_sample(w, ev2, seed=42)
        self.assertEqual(r2["stage"], "review")
        self.assertFalse(r2["eligible"])

    def test_event_inherits_state_anchor(self):
        b = prepare_brief("b", ["s"], anchor="A1")
        w = boot_from_brief(b)
        p = {"value": 1.0, "basis": "fiction-calibrated", "interval": "per-day"}
        ev = propose_world_event(w, event_id="ev-anchor", kind="ordinary",
                                  description="x", probability=dict(p))
        self.assertEqual(ev.anchor, "A1")
        self.assertEqual(review_and_sample(w, ev, seed=1)["stage"], "sample")
        other = propose_world_event(w, event_id="ev-other", kind="ordinary",
                                     description="y", anchor="A2", probability=dict(p))
        r = review_and_sample(w, other, seed=1)
        self.assertEqual(r["stage"], "review")
        self.assertFalse(r["eligible"])
        self.assertTrue(any("anchor mismatch" in x for x in r["reasons"]))

    def test_story_packet_shape(self):
        b = prepare_brief("Vacua works", ["src"])
        w = boot_from_brief(b)
        add_presence_from_record(w, {"id": "vacua", "kind": "person",
                                      "comfort": {"physical": "tired"}})
        pkt = produce_story_packet(w, b, [{"event_id": "e1", "outcome": "OCCURRED"}])
        self.assertEqual(pkt["schema"], "BOOK-VACUA-STORY-PACKET/1")
        self.assertEqual(pkt["status"], "OPEN_PROPOSAL")
        self.assertIn("vacua", pkt["comfort"])
        self.assertEqual(pkt["world_snapshot"]["presences"]["vacua"]["kind"], "person")

    def test_sar_proposal_not_approved(self):
        b = prepare_brief("b", ["s"])
        w = boot_from_brief(b)
        add_presence_from_record(w, {"id": "vacua", "kind": "person"})
        pkt = produce_story_packet(w, b, [])
        sar = to_sar_proposal(pkt, session_id="s1", base_ledger_rev="r1")
        self.assertFalse(sar["user_approved"])
        self.assertEqual(sar["origin"], "assistant-proposal")
        self.assertIn("vacua", sar["entities"])

    def test_interdisciplinary_review(self):
        ev = {"species_or_kind": "tiger", "habitat": "forest", "behavior": "resting"}
        r = interdisciplinary_review(ev, lenses=["biology_ecology"])
        self.assertTrue(r[0]["pass"])
        r_all = interdisciplinary_review({})
        self.assertEqual(len(r_all), 25)

    def test_holistic_run_end_to_end(self):
        result = holistic_run(
            brief="Vacua tends the restaurant while Rhoric rests.",
            sources=["WORKING-BIBLE.md#sec7"],
            presences=[
                {"id": "vacua", "kind": "person", "limits": ["cannot_fight"],
                 "goals": ["survive"], "comfort": {"physical": "tired", "emotional": "unknown"}},
                {"id": "rhoric", "kind": "animal_tiger", "goals": ["rest"],
                 "comfort": {"physical": "unknown"}},
            ],
            events=[
                {"event_id": "ev-quiet", "kind": "quiet", "description": "uneventful evening",
                 "probability": {"value": 0.7, "basis": "fiction-calibrated", "interval": "per-day"}},
                {"event_id": "ev-news", "kind": "news", "description": "rumor of cult activity",
                 "probability": {"value": 0.4, "basis": "exploratory", "interval": "per-day"}},
            ],
            seed=42,
        )
        pkt = result["packet"]
        self.assertEqual(pkt["status"], "OPEN_PROPOSAL")
        self.assertEqual(len(pkt["world_snapshot"]["presences"]), 2)
        self.assertEqual(len(result["field_reviews"]), 2)
        self.assertEqual(len(result["field_reviews"][0]), 25)
        self.assertFalse(result["sar_proposal"]["user_approved"])


if __name__ == "__main__":
    unittest.main()
