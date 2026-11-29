import queue
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from gate import app, reconcile

REPO, CTX = "KingVacua/VacuaInterval", "vacua/hosted-gate"
NOW = datetime(2026, 11, 29, 6, 0, tzinfo=timezone.utc)
A, B, C = "a" * 40, "b" * 40, "c" * 40


def ago(seconds):
    return (NOW - timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


def pr(sha, repo=REPO):
    return {"head": {"sha": sha, "repo": {"full_name": repo}}}


def status(state, age=10, context=CTX):
    return {"context": context, "state": state, "created_at": ago(age)}


def fake_get(prs, by_sha):
    def get(path):
        if "/pulls?" in path:
            return prs
        return by_sha[path.split("/commits/")[1].split("/")[0]]
    return get


class DecisionTests(unittest.TestCase):
    def test_no_status_needs_gate_and_final_states_do_not(self):
        self.assertTrue(reconcile.needs_gate([], CTX, 1800, NOW))
        for state in ("success", "failure", "error"):
            self.assertFalse(reconcile.needs_gate([status(state, 99999)], CTX, 1800, NOW))

    def test_pending_is_stale_only_after_threshold(self):
        self.assertFalse(reconcile.needs_gate([status("pending", 60)], CTX, 1800, NOW))
        self.assertTrue(reconcile.needs_gate([status("pending", 3600)], CTX, 1800, NOW))
        self.assertTrue(reconcile.needs_gate([status("pending", 60)], CTX, 0, NOW))

    def test_only_latest_status_for_our_context_counts(self):
        newest_first = [status("success", 5, "other/ci"), status("success", 50), status("pending", 900)]
        self.assertFalse(reconcile.needs_gate(newest_first, CTX, 0, NOW))
        self.assertTrue(reconcile.needs_gate([status("failure", 5, "other/ci")], CTX, 1800, NOW))


class HeadTests(unittest.TestCase):
    def test_skips_forks_bad_shas_and_gated_heads(self):
        prs = [pr(A), pr(B, "someone/fork"), pr("not-a-sha"), pr(C)]
        get = fake_get(prs, {A: [], C: [status("success")]})
        self.assertEqual(reconcile.unreported_heads(get, REPO, CTX, 1800, NOW), [A])

    def test_status_read_error_skips_only_that_pr(self):
        get = fake_get([pr(A), pr(B)], {B: []})
        with self.assertLogs("gate", "ERROR"):
            self.assertEqual(reconcile.unreported_heads(get, REPO, CTX, 1800, NOW), [B])


class SweepTests(unittest.TestCase):
    def gate(self, depth=16):
        return app.Gate(b"s", "tok", REPO, ["main"], [["true"]], depth=depth)

    def test_queues_new_heads_but_not_ones_already_waiting(self):
        gate = self.gate()
        gate.jobs.put_nowait(A)
        get = fake_get([pr(A), pr(B)], {A: [], B: []})
        self.assertEqual(reconcile.sweep(gate, get, CTX, 1800, NOW), 1)
        self.assertEqual(list(gate.jobs.queue), [A, B])

    def test_full_queue_stops_without_error(self):
        gate = self.gate(depth=1)
        get = fake_get([pr(A), pr(B)], {A: [], B: []})
        self.assertEqual(reconcile.sweep(gate, get, CTX, 1800, NOW), 1)

    def test_loop_first_round_treats_pending_as_orphaned_then_uses_threshold(self):
        calls = []
        with mock.patch.object(reconcile, "sweep", side_effect=lambda g, get, ctx, stale: calls.append(stale)):
            reconcile.loop(object(), None, CTX, 600, 1800, sleep=lambda s: None, rounds=3)
        self.assertEqual(calls, [0, 1800, 1800])

    def test_loop_survives_a_failed_sweep(self):
        with mock.patch.object(reconcile, "sweep", side_effect=[RuntimeError("x"), 0]):
            with self.assertLogs("gate", "ERROR"):
                reconcile.loop(object(), None, CTX, 600, 1800, sleep=lambda s: None, rounds=2)


if __name__ == "__main__":
    unittest.main()
