"""Synthetic credentials only; unit tests do not certify deployment."""
import asyncio
import hashlib
import json
import unittest
from identity_gate import IdentityGate

TOKEN = b"synthetic-test-only-credential-1234567890"

class IdentityGateTests(unittest.TestCase):
    def request(self, case="ok"):
        row = dict(id="connector_reader", sha256=hashlib.sha256(TOKEN).hexdigest(), expires_at=2000, enabled=True, scopes=["book-vacua:read"])
        policy = dict(version=1, principals=[row])
        env, calls, messages = {}, [], []
        headers = [(b"authorization", b"Bearer " + TOKEN)]
        if case == "expired": row["expires_at"] = 999
        if case == "expiry_boundary": row["expires_at"] = 1000
        if case == "revoked": row["enabled"] = False
        if case == "no_scope": row["scopes"] = []
        if case == "write_scope": row["scopes"] = ["write"]
        if case == "duplicate_id": policy["principals"].append(dict(row, sha256="b" * 64))
        if case == "duplicate_digest": policy["principals"].append(dict(row, id="another"))
        if case == "bad_version": policy["version"] = True
        env["SEEL_IDENTITIES_JSON"] = json.dumps(policy)
        if case == "missing": headers = []
        if case == "duplicate_header": headers *= 2
        if case == "wrong": headers = [(b"authorization", b"Bearer " + b"x" * 40)]
        if case == "short": headers = [(b"authorization", b"Bearer short")]
        if case == "case": headers = [(b"Authorization", b"bEaReR " + TOKEN)]
        if case == "no_policy": env.clear()
        if case == "malformed": env["SEEL_IDENTITIES_JSON"] = "{"
        if case == "duplicate_key": env["SEEL_IDENTITIES_JSON"] = '{"version":1,"version":1}'
        if case in ("stop", "bad_stop"): env["SEEL_STOP"] = "1" if case == "stop" else "invalid"
        async def inner(scope, receive, send):
            calls.append(scope)
            await send(dict(type="http.response.start", status=204, headers=[]))
        async def receive(): return dict(type="http.request", body=b"")
        async def send(message): messages.append(message)
        scope = dict(type="http", headers=headers)
        with self.assertLogs("seel.identity", level="INFO") as logs:
            asyncio.run(IdentityGate(inner, env, lambda: 1000)(scope, receive, send))
        evidence = (str(messages) + str(logs.output)).encode()
        self.assertNotIn(TOKEN, evidence)
        self.assertNotIn(row["sha256"].encode(), evidence)
        self.assertNotIn("seel.identity", scope)
        return messages[0]["status"], calls

    def test_decision_matrix(self):
        expected = {"ok":204, "case":204, "missing":401, "wrong":401, "short":401,
            "duplicate_header":401, "expired":401, "expiry_boundary":401, "revoked":401,
            "no_scope":403, "write_scope":503, "duplicate_id":503, "duplicate_digest":503,
            "bad_version":503, "no_policy":503, "malformed":503, "duplicate_key":503,
            "stop":503, "bad_stop":503}
        for case, status in expected.items():
            with self.subTest(case=case):
                actual, calls = self.request(case)
                self.assertEqual(actual, status)
                self.assertEqual(len(calls), int(status == 204))
                if calls:
                    self.assertEqual(calls[0]["seel.identity"]["principal"], "connector_reader")

    def test_websocket_denied(self):
        messages = []
        async def send(message): messages.append(message)
        asyncio.run(IdentityGate(None)({"type":"websocket"}, None, send))
        self.assertEqual(messages, [{"type":"websocket.close", "code":1008}])

if __name__ == "__main__": unittest.main()
