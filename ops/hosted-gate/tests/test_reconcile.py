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

    def test_error_is_retried_after_the_delay_up_to_the_cap(self):
        retry = dict(retry_after=300, max_retries=2)
        self.assertTrue(reconcile.needs_gate([status("error", 600)], CTX, 1800, NOW, **retry))
        self.assertFalse(reconcile.needs_gate([status("error", 60)], CTX, 1800, NOW, **retry))
        two = [status("error", 600), status("pending", 700), status("error", 1300), status("pending", 1400)]
        self.assertTrue(reconcile.needs_gate(two, CTX, 1800, NOW, **retry))
        three = [status("error", 600), status("pending", 700), status("error", 1300),
                 status("pending", 1400), status("error", 2000), status("pending", 2100)]
        self.assertFalse(reconcile.needs_gate(three, CTX, 1800, NOW, **retry))

    def test_error_is_final_unless_retries_are_enabled(self):
        old_error = [status("error", 99999)]
        self.assertFalse(reconcile.needs_gate(old_error, CTX, 1800, NOW))
        self.assertFalse(reconcile.needs_gate(old_error, CTX, 1800, NOW, retry_after=0, max_retries=0))

    def test_only_a_latest_error_is_retried(self):
        retry = dict(retry_after=0, max_retries=5)
        self.assertFalse(reconcile.needs_gate([status("success", 5), status("error", 900)], CTX, 1800, NOW, **retry))
        self.assertFalse(reconcile.needs_gate([status("failure", 99999)], CTX, 1800, NOW, **retry))
        self.assertFalse(reconcile.needs_gate([status("pending", 60), status("error", 900)], CTX, 1800, NOW, **retry))

    def test_errors_from_other_contexts_do_not_count_toward_the_cap(self):
        entries = [status("error", 600)] + [status("error", 700, "other/ci")] * 3
        self.assertTrue(reconcile.needs_gate(entries, CTX, 1800, NOW, retry_after=300, max_retries=1))


class HeadTests(unittest.TestCase):
    def test_skips_forks_bad_shas_and_gated_heads(self):
        prs = [pr(A), pr(B, "someone/fork"), pr("not-a-sha"), pr(C)]
        get = fake_get(prs, {A: [], C: [status("success")]})
        self.assertEqual(reconcile.unreported_heads(get, REPO, CTX, 1800, NOW), [A])

    def test_status_read_error_skips_only_that_pr(self):
        get = fake_get([pr(A), pr(B)], {B: []})
        with self.assertLogs("gate", "ERROR"):
            self.assertEqual(reconcile.unreported_heads(get, REPO, CTX, 1800, NOW), [B])

    def test_retry_settings_reach_the_decision(self):
        get = fake_get([pr(A)], {A: [status("error", 600)]})
        self.assertEqual(reconcile.unreported_heads(get, REPO, CTX, 1800, NOW), [])
        self.assertEqual(reconcile.unreported_heads(get, REPO, CTX, 1800, NOW, retry_after=300, max_retries=1), [A])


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
        with mock.patch.object(reconcile, "sweep", side_effect=lambda g, get, ctx, stale, **kw: calls.append(stale)):
            reconcile.loop(object(), None, CTX, 600, 1800, sleep=lambda s: None, rounds=3)
        self.assertEqual(calls, [0, 1800, 1800])

    def test_loop_survives_a_failed_sweep(self):
        with mock.patch.object(reconcile, "sweep", side_effect=[RuntimeError("x"), 0]):
            with self.assertLogs("gate", "ERROR"):
                reconcile.loop(object(), None, CTX, 600, 1800, sleep=lambda s: None, rounds=2)

    def test_sweep_requeues_an_errored_head_only_when_retries_are_enabled(self):
        get = fake_get([pr(A)], {A: [status("error", 600)]})
        self.assertEqual(reconcile.sweep(self.gate(), get, CTX, 1800, NOW), 0)
        gate = self.gate()
        self.assertEqual(reconcile.sweep(gate, get, CTX, 1800, NOW, retry_after=300, max_retries=1), 1)
        self.assertEqual(list(gate.jobs.queue), [A])

    def test_loop_passes_retry_settings_to_every_round(self):
        seen = []
        with mock.patch.object(reconcile, "sweep", side_effect=lambda g, get, ctx, stale, **kw: seen.append(kw)):
            reconcile.loop(object(), None, CTX, 600, 1800, sleep=lambda s: None, rounds=2, retry_after=300, max_retries=2)
        self.assertEqual(seen, [{"retry_after": 300, "max_retries": 2, "tag": ""}] * 2)


class VersionTests(unittest.TestCase):
    def test_final_states_from_an_older_build_are_rerun_once(self):
        for state in ("success", "failure"):
            self.assertTrue(reconcile.needs_gate([status(state)], CTX, 1800, NOW, tag="[gate-v2] "))
            old = {**status(state), "description": "[gate-v1] 2 command(s) passed"}
            self.assertTrue(reconcile.needs_gate([old], CTX, 1800, NOW, tag="[gate-v2] "))
            new = {**status(state), "description": "[gate-v2] 2 command(s) passed"}
            self.assertFalse(reconcile.needs_gate([new], CTX, 1800, NOW, tag="[gate-v2] "))

    def test_no_tag_keeps_final_states_final(self):
        for state in ("success", "failure"):
            self.assertFalse(reconcile.needs_gate([status(state)], CTX, 1800, NOW))
            self.assertFalse(reconcile.needs_gate([status(state)], CTX, 1800, NOW, tag=""))

    def test_tag_reaches_the_sweep(self):
        get = fake_get([pr(A)], {A: [{**status("failure"), "description": "[gate-v1] x"}]})
        gate = app.Gate(b"s", "tok", REPO, ["main"], [["true"]])
        self.assertEqual(reconcile.sweep(gate, get, CTX, 1800, NOW, tag="[gate-v2] "), 1)
        self.assertEqual(list(gate.jobs.queue), [A])


if __name__ == "__main__":
    unittest.main()
