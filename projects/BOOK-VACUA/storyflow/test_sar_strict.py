"""Strict parsing regressions. Approval type is not approval authenticity."""
import unittest
from sar import SAR, SALError

class StrictParsingTests(unittest.TestCase):
    def payload(self):
        return dict(sar_id="s-1", session_id="session-1", base_ledger_rev="0",
                    kind="event", entities=["Vacua"], content="An OPEN beat.")

    def test_nonboolean_approval_rejected(self):
        for value in ("false", "true", 0, 1, None, [], {}):
            with self.subTest(value=value), self.assertRaises(SALError):
                SAR.from_dict(dict(self.payload(), origin="user", user_approved=value))

    def test_missing_origin_remains_unapproved_proposal(self):
        sar = SAR.from_dict(self.payload())
        self.assertEqual(sar.origin, "assistant-proposal")
        self.assertIs(sar.user_approved, False)

    def test_missing_origin_cannot_claim_approval(self):
        with self.assertRaises(SALError):
            SAR.from_dict(dict(self.payload(), user_approved=True))

    def test_assistant_cannot_claim_approval(self):
        with self.assertRaises(SALError):
            SAR.from_dict(dict(self.payload(), origin="assistant-proposal", user_approved=True))

    def test_explicit_user_record_roundtrips(self):
        sar = SAR.from_dict(dict(self.payload(), origin="user", user_approved=True))
        self.assertEqual(SAR.from_dict(sar.to_dict()).to_dict(), sar.to_dict())

    def test_string_entities_not_split_into_characters(self):
        with self.assertRaises(SALError):
            SAR.from_dict(dict(self.payload(), entities="Vacua"))

    def test_direct_validation_rejects_coercion(self):
        for value in ("false", 0, 1):
            sar = SAR.from_dict(self.payload())
            sar.user_approved = value
            with self.subTest(value=value), self.assertRaises(SALError):
                sar.validate()

    def test_tampered_hash_rejected_at_parse(self):
        payload = SAR.from_dict(self.payload()).to_dict()
        payload["content"] = "Changed without updating hash"
        with self.assertRaises(SALError):
            SAR.from_dict(payload)

if __name__ == "__main__":
    unittest.main(verbosity=2)
