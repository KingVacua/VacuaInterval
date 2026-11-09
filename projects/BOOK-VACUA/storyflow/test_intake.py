import unittest
from intake import IntakeError, prepare_proposal

class IntakeTests(unittest.TestCase):
    def payload(self):
        return dict(sar_id="sar-1", session_id="session-1", base_ledger_rev="rev-1",
                    kind="event", entities=["Vacua"], content="A proposed scene.",
                    origin="assistant-proposal", user_approved=False)

    def test_detached_proposal(self):
        source = self.payload()
        result = prepare_proposal(source)
        result["entities"].append("Helena")
        self.assertEqual(source["entities"], ["Vacua"])
        self.assertIs(result["user_approved"], False)

    def test_approval_rejected(self):
        for value in (True, "false", "true", 0, 1, None, []):
            with self.subTest(value=value), self.assertRaises(IntakeError):
                prepare_proposal(dict(self.payload(), user_approved=value))

    def test_paths_rejected(self):
        for field in ("sar_id", "session_id"):
            for value in ("../escape", "a/b", "a\\b", ".", "..", "", "a" * 129):
                with self.subTest(field=field, value=value), self.assertRaises(IntakeError):
                    prepare_proposal(dict(self.payload(), **{field: value}))

    def test_origin_required(self):
        for origin in (None, "user", "system"):
            with self.subTest(origin=origin), self.assertRaises(IntakeError):
                prepare_proposal(dict(self.payload(), origin=origin))

    def test_shape_limits(self):
        for change in ({"unknown": 1}, {"entities": "Vacua"}, {"entities": [1]},
                       {"content": " "}, {"content": "x" * 65537},
                       {"base_ledger_rev": ""}, {"kind": []}):
            with self.subTest(change=list(change)), self.assertRaises(IntakeError):
                prepare_proposal(dict(self.payload(), **change))

if __name__ == "__main__":
    unittest.main()
