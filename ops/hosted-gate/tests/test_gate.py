import hashlib
import hmac
import json
import unittest
import urllib.error
from unittest import mock

from gate import statuses
from gate.events import target_for
from gate.signature import verify_signature

SHA = "a" * 40
REPO = "KingVacua/VacuaInterval"


def sign(secret, body):
    return "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()


class SignatureTests(unittest.TestCase):
    def test_valid_and_invalid(self):
        body = b'{"a":1}'
        self.assertTrue(verify_signature(b"s", body, sign(b"s", body)))
        self.assertFalse(verify_signature(b"s", body, sign(b"x", body)))
        self.assertFalse(verify_signature(b"s", body + b" ", sign(b"s", body)))

    def test_missing_malformed_empty_secret(self):
        body = b"{}"
        self.assertFalse(verify_signature(b"s", body, None))
        self.assertFalse(verify_signature(b"s", body, "sha1=abc"))
        self.assertFalse(verify_signature(b"s", body, "sha256=short"))
        self.assertFalse(verify_signature(b"", body, sign(b"", body)))

    def test_github_published_test_vector(self):
        header = "sha256=757107ea0eb2509fc211221cce984b8a37570b6d7586c22c46f4379c8b043e17"
        self.assertTrue(verify_signature(b"It's a Secret to Everybody", b"Hello, World!", header))


class EventTests(unittest.TestCase):
    def pr(self, action="synchronize", head_repo=REPO, repo=REPO):
        return {"action": action, "repository": {"full_name": repo},
                "pull_request": {"head": {"sha": SHA, "repo": {"full_name": head_repo}}}}

    def test_pr_routing(self):
        b = {"main"}
        self.assertEqual(target_for("pull_request", self.pr(), REPO, b), SHA)
        self.assertIsNone(target_for("pull_request", self.pr("closed"), REPO, b))
        self.assertIsNone(target_for("pull_request", self.pr(head_repo="evil/fork"), REPO, b))
        self.assertIsNone(target_for("pull_request", self.pr(repo="other/repo"), REPO, b))

    def test_pr_deleted_head_repo(self):
        p = self.pr()
        p["pull_request"]["head"]["repo"] = None
        self.assertIsNone(target_for("pull_request", p, REPO, {"main"}))

    def test_push_routing(self):
        b = {"main"}
        base = {"repository": {"full_name": REPO}, "ref": "refs/heads/main", "after": SHA}
        self.assertEqual(target_for("push", base, REPO, b), SHA)
        self.assertIsNone(target_for("push", {**base, "ref": "refs/heads/dev"}, REPO, b))
        self.assertIsNone(target_for("push", {**base, "after": "0" * 40}, REPO, b))
        self.assertIsNone(target_for("issues", base, REPO, b))


class StatusTests(unittest.TestCase):
    def test_payload_and_validation(self):
        req = statuses.build_request("t", REPO, SHA, "failure", "x" * 300, "vacua/hosted-gate")
        body = json.loads(req.data)
        self.assertEqual(len(body["description"]), 140)
        self.assertEqual(body["state"], "failure")
        self.assertTrue(req.full_url.endswith(f"/repos/{REPO}/statuses/{SHA}"))
        for bad in [("t", REPO, SHA, "ok", "d", "c"), ("t", "a/b/../c", SHA, "success", "d", "c"),
                    ("t", REPO, "zz", "success", "d", "c")]:
            with self.assertRaises(ValueError):
                statuses.build_request(*bad)

    def test_retry_then_raise(self):
        err = urllib.error.URLError("down")
        with mock.patch.object(statuses.urllib.request, "urlopen", side_effect=err) as op, \
             mock.patch.object(statuses.time, "sleep"):
            with self.assertRaises(urllib.error.URLError):
                statuses.set_status("t", REPO, SHA, "pending", "d", "c", retries=3)
        self.assertEqual(op.call_count, 3)


if __name__ == "__main__":
    unittest.main()
