import unittest

from design.connection_admission import admit
from design.energy import label_energy
from design.intake import classify_intake
from design.workflow import commit_gate


class DesignFixtureTests(unittest.TestCase):
    def test_incomplete_intake_is_quarantined(self):
        result = classify_intake({"kind": "observation"})
        self.assertEqual(result["decision"], "deny")
        self.assertEqual(result["status"], "QUARANTINED")

    def test_incomplete_connection_is_denied(self):
        result = admit({"connection_id": "AP-CONN-2026-001", "status": "PROPOSED"})
        self.assertEqual(result["decision"], "DENY")

    def test_tokens_are_not_joules(self):
        result = label_energy({"label": "MEASURED", "unit": "tokens", "value": 10})
        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "not_joules")

    def test_missing_energy_is_not_zero(self):
        result = label_energy({"label": "UNAVAILABLE", "unit": "J", "value": None})
        self.assertEqual(result["label"], "UNAVAILABLE")
        self.assertNotEqual(result.get("value"), 0)

    def test_blocked_workflow_cannot_commit(self):
        result = commit_gate({"certainty_state": "BLOCKED", "objective": "x"})
        self.assertEqual(result["state"], "blocked")


if __name__ == "__main__":
    unittest.main()
