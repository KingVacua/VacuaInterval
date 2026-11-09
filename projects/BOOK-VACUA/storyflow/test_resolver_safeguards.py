"""Resolver safeguards and open-boundary regressions.

All tests assert the intended safe outcome. The three BoundaryProbes expose
unresolved defects and must remain ordinary failures until repaired.
Run with unittest discovery from projects/BOOK-VACUA/storyflow.
"""
import copy
import importlib.util
import sys
import tempfile
import time
import unittest
from pathlib import Path

PKG = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "storyflow", PKG / "__init__.py", submodule_search_locations=[str(PKG)])
storyflow = importlib.util.module_from_spec(_spec)
sys.modules["storyflow"] = storyflow
_spec.loader.exec_module(storyflow)

from storyflow.sar import SAR, SALError
from storyflow.ledger import Ledger
from storyflow.resolve import classify, apply, Decision
from storyflow.drivers import LocalFS
from storyflow.integrator import Integrator


def record(id="new", **kw):
    data = dict(sar_id=id, session_id="s1", base_ledger_rev="0", kind="event",
                entities=["Helena"], content="Helena trains in the rain at the old mill.",
                time_anchor={"thread": "main", "confidence": "high"},
                origin="user", user_approved=False)
    data.update(kw)
    return SAR(**data)


class ResolverFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.driver = LocalFS(self.tmp.name)
        self.ledger = Ledger(self.driver)
        self.base = self.ledger.append(record("base", user_approved=True), "CANON")
        self.entry_id = self.base["entry_id"]
        self.assertTrue(callable(self.id), "Fixture must preserve unittest.TestCase.id()")
        self.before = copy.deepcopy(self.base)

    def revision(self, **kw):
        data = dict(kind="revision", supersedes=self.entry_id,
                    content="Helena waits in the snow.", changes={"content": "snow"})
        data.update(kw)
        return record(**data)

    def variant_unchanged(self, sar, action="VARIANT"):
        before = copy.deepcopy(self.base)
        decision = classify(sar, self.ledger)
        self.assertEqual(decision.action, action)
        result = apply(sar, self.ledger, decision)
        self.assertEqual(self.base, before)
        self.assertIn(result["variant_id"], self.ledger.data["variants"])
        return result


class TestResolverSafeguards(ResolverFixture):
    def test_unapproved_revision_preserved(self):
        self.variant_unchanged(self.revision())

    def test_approved_revision_not_auto_promoted(self):
        self.variant_unchanged(self.revision(user_approved=True))

    def test_locked_revision_unchanged(self):
        self.base["status"] = "LOCKED"
        self.variant_unchanged(self.revision(), "LOCKED_VARIANT")

    def test_missing_target_preserved(self):
        result = self.variant_unchanged(self.revision(supersedes="absent"))
        self.assertEqual(result["base"], "(missing)")

    def test_unapproved_duplicate_cannot_mutate_canon(self):
        self.variant_unchanged(record())

    def test_unapproved_fold_cannot_mutate_canon(self):
        self.variant_unchanged(record(content=self.base["content"] + " quietly."))

    def test_unapproved_echo_cannot_add_canon_backlink(self):
        self.variant_unchanged(record(
            content=self.base["content"] + " at dusk.",
            time_anchor={"thread": "other", "confidence": "high"}))

    def test_locked_duplicate_cannot_change_provenance(self):
        self.base["status"] = "LOCKED"
        self.variant_unchanged(record(user_approved=True), "LOCKED_VARIANT")

    def test_retired_entry_unchanged(self):
        self.base["status"] = "RETIRED"
        self.variant_unchanged(record(user_approved=True))

    def test_superseded_entry_unchanged(self):
        self.base["status"] = "SUPERSEDED"
        self.variant_unchanged(record(user_approved=True))

    def test_forged_fast_forward_rejected(self):
        with self.assertRaises(ValueError):
            apply(self.revision(), self.ledger, Decision("FAST_FORWARD", self.entry_id))
        self.assertEqual(self.base, self.before)

    def test_forged_merge_rejected(self):
        with self.assertRaises(ValueError):
            apply(self.revision(), self.ledger, Decision("MERGE", self.entry_id))
        self.assertEqual(self.base, self.before)

    def test_changed_target_policy_rechecked(self):
        sar = record(user_approved=True)
        decision = classify(sar, self.ledger)
        self.base["status"] = "LOCKED"
        with self.assertRaises(ValueError):
            apply(sar, self.ledger, decision)

    def test_malformed_revision_changes_rejected(self):
        for changes in ([], ["status"], "status", {}, None):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                classify(self.revision(changes=changes), self.ledger)

    def test_direct_nonboolean_approval_rejected(self):
        for value in ("false", "true", 0, 1, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                classify(record(user_approved=value), self.ledger)

    def test_assistant_claimed_approval_rejected(self):
        with self.assertRaises(ValueError):
            classify(record(origin="assistant-proposal", user_approved=True), self.ledger)

    def test_control_field_injection_rejected_at_record_boundary(self):
        # Stricter than variant containment: forged control fields never reach the resolver.
        with self.assertRaises(SALError):
            self.revision(changes={
                "status": "LOCKED", "entry_id": "forged", "provenance": ["fake"]}).validate()
        self.assertEqual(self.base, self.before)

    def test_open_addition_still_works(self):
        sar = record("rhoric", entities=["Rhoric"], content="A cub sleeps beneath the roots.")
        result = apply(sar, self.ledger, classify(sar, self.ledger))
        self.assertEqual(result["status"], "OPEN")

    def test_revision_persisted_and_retry_is_idempotent(self):
        self.ledger.save()
        self.revision().save(self.driver)
        first = Integrator(self.driver, quiet_seconds=0, clock=time.time).run()
        second = Integrator(self.driver, quiet_seconds=0, clock=time.time).run()
        self.assertTrue(first.ok())
        self.assertTrue(second.ok())
        self.assertEqual(first.applied, 1)
        self.assertEqual(second.applied, 0)
        self.assertEqual(second.ledger_rev_after, first.ledger_rev_after)
        saved = Ledger.load(self.driver)
        self.assertEqual(saved.get(self.entry_id), self.before)
        self.assertIn("var-new", saved.data["variants"])


class TestBoundaryProbes(ResolverFixture):
    def test_parser_string_false_must_not_promote(self):
        payload = record("forged", entities=["Vacua"],
                         content="An unrelated new beat.").to_dict()
        payload["user_approved"] = "false"
        try:
            sar = SAR.from_dict(payload)
            entry = apply(sar, self.ledger, classify(sar, self.ledger))
        except ValueError:
            self.assertEqual(self.base, self.before)
            self.assertEqual(len(self.ledger.entries()), 1)
            return
        self.assertEqual(entry["status"], "OPEN")

    def test_direct_ledger_revision_must_not_bypass_policy(self):
        try:
            self.ledger.fast_forward(self.revision())
        except ValueError:
            pass
        self.assertEqual(self.base, self.before)
        self.assertEqual(len(self.ledger.entries()), 1)

    def test_stored_variant_detached_from_mutable_input(self):
        sar = self.revision()
        variant = apply(sar, self.ledger, classify(sar, self.ledger))
        sar.changes["content"] = "mutated after acceptance"
        self.assertEqual(variant["changes"]["content"], "snow")


if __name__ == "__main__":
    unittest.main(verbosity=2)
