import hashlib
import hmac
import json
import logging
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from gate import app

SECRET, REPO, SHA = b"s3cret", "KingVacua/VacuaInterval", "a" * 40
PR = json.dumps({"action": "opened", "repository": {"full_name": REPO},
                 "pull_request": {"head": {"sha": SHA, "repo": {"full_name": REPO}}}}).encode()


def sign(body, secret=SECRET):
    return "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.gate = app.Gate(SECRET, "tok", REPO, ["main"], [["true"]], depth=1)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(self.gate))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_port}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def post(self, body, sig=None, event="pull_request", delivery="d1", path="/webhook"):
        headers = {"X-GitHub-Event": event, "X-GitHub-Delivery": delivery,
                   "X-Hub-Signature-256": sig or sign(body)}
        req = urllib.request.Request(self.base + path, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_signature_dedupe_and_ping(self):
        self.assertEqual(self.post(PR, sig="sha256=bad"), 401)
        self.assertTrue(self.gate.jobs.empty())
        self.assertEqual(self.post(PR), 202)
        self.assertEqual(self.gate.jobs.get_nowait(), SHA)
        self.assertEqual(self.post(PR), 200)
        self.assertTrue(self.gate.jobs.empty())
        self.assertEqual(self.post(b"{}", event="ping", delivery="p"), 200)

    def test_bad_json_unknown_path_health_and_ignored_event(self):
        self.assertEqual(self.post(b"not json"), 400)
        self.assertEqual(self.post(PR, path="/other"), 404)
        self.assertEqual(self.post(PR, event="issues", delivery="i1"), 202)
        self.assertTrue(self.gate.jobs.empty())
        with urllib.request.urlopen(self.base + "/healthz", timeout=5) as r:
            self.assertEqual(r.status, 200)

    def test_oversized_body_rejected_before_read(self):
        with mock.patch.object(app, "MAX_BODY", 10):
            self.assertEqual(self.post(PR), 413)
        self.assertTrue(self.gate.jobs.empty())

    def test_queue_full_returns_503_and_allows_redelivery(self):
        self.assertEqual(self.post(PR, delivery="d1"), 202)
        self.assertEqual(self.post(PR, delivery="d2"), 503)
        self.gate.jobs.get_nowait()
        self.assertEqual(self.post(PR, delivery="d2"), 202)


class ProcessTests(unittest.TestCase):
    def run_process(self, **patch):
        gate = app.Gate(SECRET, "tok", REPO, ["main"], [["true"]])
        with mock.patch.object(app.statuses, "set_status") as st, \
                mock.patch.object(app.runner, "run_gate", **patch):
            logging.disable(logging.CRITICAL)
            self.addCleanup(logging.disable, logging.NOTSET)
            gate.process(SHA)
        return [c.args[3] for c in st.call_args_list]

    def test_process_states(self):
        self.assertEqual(self.run_process(return_value=(True, "ok")), ["pending", "success"])
        self.assertEqual(self.run_process(return_value=(False, "no")), ["pending", "failure"])
        self.assertEqual(self.run_process(side_effect=RuntimeError("x")), ["pending", "error"])

    def test_descriptions_carry_the_gate_version_tag(self):
        gate = app.Gate(SECRET, "tok", REPO, ["main"], [["true"]])
        with mock.patch.object(app.statuses, "set_status") as st, \
                mock.patch.object(app.runner, "run_gate", return_value=(False, "failed (1): x")):
            gate.process(SHA)
        self.assertEqual([c.args[4] for c in st.call_args_list],
                         [app.STATUS_TAG + "running hosted gate", app.STATUS_TAG + "failed (1): x"])


if __name__ == "__main__":
    unittest.main()
