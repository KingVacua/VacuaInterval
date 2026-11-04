"""Storyflow regression tests.

Runs against the package in place (hyphenated parent dirs are not importable),
so the suite is bootstrapped through importlib under the alias `storyflow`.

Run:  python -m pytest projects/BOOK-VACUA/storyflow/test_storyflow.py -v
  or: python projects/BOOK-VACUA/storyflow/test_storyflow.py
"""
import importlib.util
import json
import os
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

from storyflow.sar import SAR, SALError  # noqa: E402
from storyflow.ledger import Ledger  # noqa: E402
from storyflow.resolve import classify  # noqa: E402
from storyflow.integrator import Integrator  # noqa: E402
from storyflow.steps import pull, push, checkpoint_prompt  # noqa: E402
from storyflow.boot import bootstrap  # noqa: E402
from storyflow.bus import PowerBus  # noqa: E402
from storyflow.drivers import LocalFS  # noqa: E402


def make_sar(session="s1", kind="event", entities=("helena",), content=None,
             anchor=None, approved=True, **kw):
    return SAR(
        sar_id=kw.get("sar_id") or f"0000000000000-{os.urandom(4).hex()}",
        session_id=session,
        base_ledger_rev=kw.get("base_ledger_rev", "0"),
        kind=kind,
        entities=list(entities),
        content=content or "Helena trains in the rain at the old mill.",
        time_anchor=anchor,
        origin=kw.get("origin", "user"),
        user_approved=approved,
        supersedes=kw.get("supersedes"),
        changes=kw.get("changes"),
    )


def conf(anchor_thread="main", confidence="high"):
    return {"thread": anchor_thread, "after": "evt-1", "before": None,
            "confidence": confidence}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.driver = LocalFS(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def integrate(self, quiet=0.0, clock=lambda: time.time()):
        return Integrator(self.driver, quiet_seconds=quiet, clock=clock).run()

    def ripen(self, path, age=100.0):
        now = time.time()
        os.utime(os.path.join(self.tmp.name, path), (now - age, now - age))


class TestSAR(Base):
    def test_validation_rejects_bad_records(self):
        with self.assertRaises(SALError):
            make_sar(kind="nonsense-kind").validate()
        with self.assertRaises(SALError):
            make_sar(content="   ").validate()
        tampered = make_sar()
        tampered.content = "tampered after hashing"
        with self.assertRaises(SALError):  # content no longer matches its hash
            tampered.validate()

    def test_push_writes_unique_files_and_is_idempotent(self):
        a = make_sar(session="alpha")
        b = make_sar(session="beta", content="Rhoric sharpens the blade.")
        p1 = push(self.driver, [a, b])
        self.assertEqual(p1["pushed"], 2)
        self.assertNotIn(os.path.dirname(p1["paths"][0]), p1["paths"][1])
        p2 = push(self.driver, [a])  # same SAR id + content: no duplicate
        self.assertEqual(p2["pushed"], 1)
        files = [f for s in os.listdir(f"{self.tmp.name}/storyflow/inbox")
                 for f in os.listdir(f"{self.tmp.name}/storyflow/inbox/{s}")]
        self.assertEqual(len(files), 2)


class TestCircuits(Base):
    def push_one(self, sar):
        push(self.driver, [sar])
        path = f"storyflow/inbox/{sar.session_id}/{sar.sar_id}.json"
        self.ripen(path)
        self.integrate()

    def test_rule1_dedupe(self):
        self.push_one(make_sar())
        self.push_one(make_sar())  # identical content -> same hash
        ledger = Ledger.load(self.driver)
        self.assertEqual(len(ledger.entries()), 1)
        entry = list(ledger.entries().values())[0]
        self.assertEqual(len(entry["provenance"]), 2)

    def test_rule2_fold(self):
        self.push_one(make_sar())
        near = make_sar(content="Helena trains in the rain at the old mill quietly.")
        self.push_one(near)
        ledger = Ledger.load(self.driver)
        self.assertEqual(len(ledger.entries()), 1)
        entry = list(ledger.entries().values())[0]
        self.assertEqual(len(entry["details"]), 1)
        self.assertIn("old mill", entry["content"])

    def test_rule3_echo(self):
        self.push_one(make_sar(anchor=conf("main")))
        echo = make_sar(anchor=conf("rhoric-thread"),
                        content="Helena trains in the rain at the old mill at dusk.")
        self.push_one(echo)
        ledger = Ledger.load(self.driver)
        self.assertEqual(len(ledger.entries()), 2)
        ids = list(ledger.entries())
        self.assertTrue(ledger.entries()[ids[0]]["links"])
        self.assertTrue(ledger.entries()[ids[1]]["links"])

    def test_rule4_append_canon_vs_open(self):
        self.push_one(make_sar(anchor=conf(), approved=True))
        self.push_one(make_sar(entities=("rhoric",), anchor=conf(),
                               content="Rhoric counts the ration crates.",
                               approved=False))
        ledger = Ledger.load(self.driver)
        statuses = sorted(e["status"] for e in ledger.entries().values())
        self.assertEqual(statuses, ["CANON", "OPEN"])

    def test_rule5_unplaced(self):
        self.push_one(make_sar(anchor=None))
        ledger = Ledger.load(self.driver)
        self.assertEqual(len(ledger.entries()), 1)
        self.assertEqual(len(ledger.data["unplaced"]), 1)
        self.assertIsNone(list(ledger.entries().values())[0]["time_anchor"])

    def test_rule6_fast_forward(self):
        """Legacy fast-forward revisions stay variants pending reviewed promotion."""
        base = make_sar()
        self.push_one(base)
        old_id = f"bov-{base.sar_id}"
        before = Ledger.load(self.driver).get(old_id)
        self.assertEqual(before["status"], "CANON")
        rev = make_sar(kind="revision", supersedes=old_id,
                       content="Helena trains in the snow at the old mill.",
                       changes={"content": "snow"})
        decision = classify(rev, Ledger.load(self.driver))
        self.assertEqual(decision.action, "VARIANT")
        self.assertEqual(decision.target_id, old_id)
        self.push_one(rev)
        ledger = Ledger.load(self.driver)
        self.assertEqual(ledger.get(old_id), before)
        self.assertEqual(len(ledger.entries()), 1)
        self.assertIsNone(ledger.get(f"bov-{rev.sar_id}"))
        variants = ledger.variants_for(old_id)
        self.assertEqual(len(variants), 1)
        variant = variants[0]
        self.assertEqual(variant["variant_id"], f"var-{rev.sar_id}")
        self.assertEqual(variant["base"], old_id)
        self.assertEqual(variant["content"], rev.content)
        self.assertEqual(variant["changes"], rev.changes)
        self.assertEqual(variant["provenance"], [rev.sar_id])
        self.assertTrue(ledger.sar_processed(rev.sar_id))
        retry = self.integrate()
        self.assertTrue(retry.ok())
        self.assertEqual(retry.applied, 0)
        after = Ledger.load(self.driver)
        self.assertEqual(after.rev, ledger.rev)
        self.assertEqual(after.get(old_id), before)
        self.assertEqual(after.variants_for(old_id), variants)

    def _assert_revision_variants(self, before, revisions, action="VARIANT"):
        ledger = Ledger.load(self.driver)
        old_id = before["entry_id"]
        self.assertEqual(ledger.get(old_id), before)
        self.assertEqual(set(ledger.entries()), {old_id})
        variants = {v["variant_id"]: v for v in ledger.variants_for(old_id)}
        expected_ids = {f"var-{sar.sar_id}" for sar in revisions}
        self.assertEqual(set(variants), expected_ids)
        self.assertEqual(set(ledger.data["variants"]), expected_ids)
        for sar in revisions:
            decision = classify(sar, ledger)
            self.assertEqual(decision.action, action)
            self.assertEqual(decision.target_id, old_id)
            self.assertIsNone(ledger.get(f"bov-{sar.sar_id}"))
            variant = variants[f"var-{sar.sar_id}"]
            self.assertEqual(variant["base"], old_id)
            self.assertEqual(variant["content"], sar.content)
            self.assertEqual(variant["changes"], sar.changes)
            self.assertEqual(variant["provenance"], [sar.sar_id])
            self.assertIs(variant["approved"], sar.user_approved)
            self.assertTrue(ledger.sar_processed(sar.sar_id))
        if action == "LOCKED_VARIANT":
            self.assertTrue(any("LOCKED" in n for n in ledger.data["notices"]))
        retry = self.integrate()
        self.assertTrue(retry.ok())
        self.assertEqual(retry.applied, 0)
        self.assertEqual(Ledger.load(self.driver).data, ledger.data)

    def test_rule7_concurrent_disjoint_merges(self):
        """Disjoint changes are preserved separately, not automatically merged."""
        base = make_sar(sar_id="rule7-base")
        self.push_one(base)
        old_id = f"bov-{base.sar_id}"
        before = Ledger.load(self.driver).get(old_id)
        first = make_sar(sar_id="rule7-first", kind="revision", supersedes=old_id,
                         content="Helena trains in the snow at the old mill.",
                         changes={"content": "snow"})
        self.push_one(first)
        self._assert_revision_variants(before, [first])
        second = make_sar(sar_id="rule7-second", kind="revision", supersedes=old_id,
                          content="Helena trains in the rain at the mill at dusk.",
                          changes={"time_anchor": conf("later")})
        self.push_one(second)
        self._assert_revision_variants(before, [first, second])

    def test_rule7_clash_becomes_variant(self):
        """Preserve both proposals across status, approval flags and arrival order."""
        original_driver = self.driver
        original_tmp = self.tmp
        try:
            for status in ("OPEN", "CANON", "LOCKED", "RETIRED", "SUPERSEDED"):
                for first_approved in (False, True):
                    for second_approved in (False, True):
                        for reverse in (False, True):
                            with self.subTest(status=status, first_approved=first_approved,
                                              second_approved=second_approved, reverse=reverse):
                                case_tmp = tempfile.TemporaryDirectory()
                                with case_tmp as root:
                                    self.tmp = case_tmp
                                    self.driver = LocalFS(root)
                                    base = make_sar(sar_id="rule7-base")
                                    self.push_one(base)
                                    old_id = f"bov-{base.sar_id}"
                                    ledger = Ledger.load(self.driver)
                                    ledger.get(old_id)["status"] = status
                                    ledger.save()  # Explicit fixture state, not a promotion path.
                                    before = Ledger.load(self.driver).get(old_id)
                                    first = make_sar(
                                        sar_id="rule7-first", kind="revision", supersedes=old_id,
                                        content="Helena trains in the snow.",
                                        changes={"content": "snow"}, approved=first_approved)
                                    second = make_sar(
                                        sar_id="rule7-second", kind="revision", supersedes=old_id,
                                        content="Helena trains in the fog.",
                                        changes={"content": "fog"}, approved=second_approved)
                                    proposals = [second, first] if reverse else [first, second]
                                    action = "LOCKED_VARIANT" if status == "LOCKED" else "VARIANT"
                                    self.push_one(proposals[0])
                                    self._assert_revision_variants(before, proposals[:1], action)
                                    self.push_one(proposals[1])
                                    self._assert_revision_variants(before, proposals, action)
        finally:
            self.driver = original_driver
            self.tmp = original_tmp

    def test_rule9_locked_entry_untouched(self):
        base = make_sar()
        self.push_one(base)
        old_id = f"bov-{base.sar_id}"
        ledger = Ledger.load(self.driver)
        ledger.entries()[old_id]["status"] = "LOCKED"
        ledger.save()
        locked_text = ledger.entries()[old_id]["content"]
        rev = make_sar(kind="revision", supersedes=old_id,
                      content="Helena trains in the fog.",
                      changes={"content": "fog"})
        self.push_one(rev)
        after = Ledger.load(self.driver)
        self.assertEqual(after.get(old_id)["status"], "LOCKED")
        self.assertEqual(after.get(old_id)["content"], locked_text)
        self.assertEqual(len(after.data["variants"]), 1)
        self.assertTrue(any("LOCKED" in n for n in after.data["notices"]))

    def test_revision_of_missing_target_is_variant(self):
        rev = make_sar(kind="revision", supersedes="bov-missing",
                       content="Ghost edit.", changes={"content": "x"})
        self.push_one(rev)
        ledger = Ledger.load(self.driver)
        self.assertEqual(len(ledger.data["variants"]), 1)


class TestIntegrator(Base):
    def push(self, sar, session=None):
        if session:
            sar.session_id = session
        push(self.driver, [sar])
        self.ripen(f"storyflow/inbox/{sar.session_id}/{sar.sar_id}.json")

    def test_quiet_period_leaves_fresh_files_alone(self):
        sar = make_sar()
        push(self.driver, [sar])
        path = f"storyflow/inbox/{sar.session_id}/{sar.sar_id}.json"
        now = time.time()
        os.utime(os.path.join(self.tmp.name, path), (now, now))  # just written
        report = self.integrate(quiet=2.0, clock=lambda: now)
        self.assertEqual(report.applied, 0)
        self.assertEqual(report.considered, 0)  # silent: left for next run
        self.ripen(path)
        report = self.integrate(quiet=2.0, clock=lambda: now)
        self.assertEqual(report.applied, 1)

    def test_rerun_is_idempotent(self):
        sar = make_sar()
        self.push(sar)
        first = self.integrate()
        second = self.integrate()
        self.assertEqual(first.applied, 1)
        self.assertEqual(second.applied, 0)
        self.assertEqual(second.ledger_rev_after, first.ledger_rev_after)

    def test_failed_run_preserves_ledger_and_file(self):
        self.driver.write_atomic(
            "storyflow/inbox/broken/bad.json", json.dumps({"sar_id": "x"}))
        self.ripen("storyflow/inbox/broken/bad.json")
        report = self.integrate()
        self.assertFalse(report.ok())
        self.assertEqual(report.ledger_rev_after, 0)  # rev never advances
        self.assertTrue(self.driver.exists("storyflow/inbox/broken/bad.json"))

    def test_concurrent_sessions_cannot_collide(self):
        a = make_sar(session="alpha")
        b = make_sar(session="beta", entities=("rhoric",),
                     content="Rhoric counts the ration crates.")
        self.push(a)
        self.push(b)
        report = self.integrate()
        self.assertTrue(report.ok())
        self.assertEqual(report.applied, 2)
        ledger = Ledger.load(self.driver)
        self.assertEqual(ledger.rev, 1)


class TestSteps(Base):
    def test_pull_returns_only_relevant_entities(self):
        self.push = None
        for entities, content in [
            (("helena",), "Helena studies the ledger."),
            (("rhoric",), "Rhoric counts the ration crates."),
        ]:
            sar = make_sar(entities=entities, content=content)
            push(self.driver, [sar])
            self.ripen(f"storyflow/inbox/{sar.session_id}/{sar.sar_id}.json")
        self.integrate()
        packet = pull(self.driver, ["helena"])
        self.assertEqual(len(packet["entries"]), 1)
        self.assertIn("helena", list(packet["entries"].values())[0]["entities"])
        self.assertEqual(packet["rev"], 1)

    def test_checkpoint_prompt(self):
        prompt = checkpoint_prompt([make_sar(), make_sar(kind="clue",
                               content="A torn letter in the mud.")])
        self.assertIn("GitHub deposit", prompt)
        self.assertIn("2 addition", prompt)


class TestBoot(Base):
    def test_bootstrap_pulls_packet_and_contract(self):
        sar = make_sar()
        push(self.driver, [sar])
        self.ripen(f"storyflow/inbox/{sar.session_id}/{sar.sar_id}.json")
        self.integrate()
        state = bootstrap(self.driver, "session-x", ["helena"])
        self.assertTrue(state["ready"])
        self.assertEqual(state["ledger_rev"], 1)
        self.assertIn("storyflow", state["contract"])
        self.assertEqual(len(state["packet"]["entries"]), 1)

    def test_bootstrap_fails_without_install(self):
        with self.assertRaises(Exception):
            bootstrap(self.driver, "session-x", ["helena"])


class TestPowerBus(unittest.TestCase):
    def test_budget_priority_and_backoff(self):
        order = []
        now = {"t": 0.0}
        bus = PowerBus(budget=1, backoff_base=10.0, clock=lambda: now["t"])
        bus.submit("sweep", "maintenance", lambda: order.append("sweep"))
        bus.submit("canon", "critical", lambda: order.append("canon"))
        c1 = bus.tick()
        self.assertEqual(order, ["canon"])  # priority wins under budget 1
        self.assertEqual(c1["run"], 1)

        def flaky():
            raise RuntimeError("transient")

        bus.submit("flaky", "integration", flaky)
        c2 = bus.tick()  # integration outranks maintenance; flaky fails
        self.assertEqual(c2["failed"], 1)
        c3 = bus.tick()  # flaky sits in backoff; sweep finally runs
        self.assertEqual(order, ["canon", "sweep"])
        self.assertEqual(c3["run"], 1)
        now["t"] = 20.0
        c4 = bus.tick()  # backoff elapsed; flaky retries
        self.assertEqual(c4["failed"], 1)
        self.assertEqual(bus.pending(), ["flaky"])  # parked, not lost

    def test_exhausted_task_is_parked_not_looped(self):
        bus = PowerBus(budget=10, max_attempts=1, clock=lambda: 0.0)

        def boom():
            raise RuntimeError("always")

        bus.submit("boom", "critical", boom)
        result = bus.drain(max_ticks=5)
        self.assertEqual(result["exhausted"], 1)
        self.assertEqual(bus.pending(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
