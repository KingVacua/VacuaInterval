"""Chapter assistant tests: minimal-effort encrypted chapter creation."""
import unittest
from world.assistant import (ChapterAssistant, AssistantError, DEFAULT_PRESENCES,
                              auto_events, detect_entities, generate_chapter_structure,
                              quick_chapter)
from world.crypto import CryptoError


PASS = "test-passphrase-123"


class AssistantTests(unittest.TestCase):
    def test_detect_entities(self):
        self.assertEqual(detect_entities("Vacua and Rhoric rest"), ["vacua", "rhoric"])
        self.assertEqual(detect_entities("Helena searches"), ["helena"])
        self.assertEqual(detect_entities("nothing named"), ["vacua"])  # default

    def test_auto_events_from_brief(self):
        evs = auto_events("Vacua discovers a hidden door and hears news", ["vacua"])
        ids = [e["event_id"] for e in evs]
        self.assertIn("auto-quiet", ids)
        self.assertIn("auto-discovery", ids)
        self.assertIn("auto-news", ids)
        self.assertLessEqual(len(evs), 4)

    def test_auto_events_max_cap(self):
        evs = auto_events("discover find news rumor fight conflict twist shock meet encounter rhoric tiger", ["vacua"])
        self.assertLessEqual(len(evs), 4)

    def test_chapter_structure(self):
        s = generate_chapter_structure("brief", ["vacua"], [
            {"event_id": "e1", "outcome": "OCCURRED"},
            {"event_id": "e2", "outcome": "NO_EVENT"},
        ])
        self.assertEqual(s["num_beats"], 2)
        self.assertEqual(s["beats"][0]["type"], "e1")
        self.assertEqual(s["beats"][1]["type"], "quiet")

    def test_chapter_structure_empty(self):
        s = generate_chapter_structure("b", ["vacua"], [])
        self.assertEqual(s["num_beats"], 1)
        self.assertEqual(s["beats"][0]["type"], "quiet")

    def test_quick_chapter_end_to_end(self):
        r = quick_chapter(PASS, "Vacua tends the restaurant while Rhoric rests", ["src"])
        self.assertEqual(r["status"], "OPEN_PROPOSAL_ENCRYPTED")
        self.assertIn("vacua", r["entities"])
        self.assertIn("rhoric", r["entities"])
        self.assertGreaterEqual(r["num_events"], 1)
        self.assertGreaterEqual(r["num_beats"], 1)
        self.assertTrue(r["encrypted_packet"])
        self.assertTrue(r["encrypted_sar_proposal"])

    def test_encrypted_output_decrypts(self):
        a = ChapterAssistant(PASS)
        r = a.create_chapter(brief="Helena finds a clue", sources=["s"])
        pkt = a.decrypt_packet(r["encrypted_packet"])
        self.assertEqual(pkt["status"], "OPEN_PROPOSAL")
        self.assertIn("chapter_structure", pkt)

    def test_wrong_passphrase_cannot_decrypt(self):
        a1 = ChapterAssistant(PASS)
        r = a1.create_chapter(brief="test brief", sources=["s"])
        a2 = ChapterAssistant("wrong-passphrase-999")
        with self.assertRaises(Exception):
            a2.decrypt_packet(r["encrypted_packet"])

    def test_empty_brief_rejected(self):
        with self.assertRaises(AssistantError):
            quick_chapter(PASS, "", ["src"])

    def test_sar_proposal_not_approved(self):
        a = ChapterAssistant(PASS)
        r = a.create_chapter(brief="Vacua works", sources=["s"])
        # a SAR blob is bound to its own purpose and must not open as a packet
        with self.assertRaises(Exception):
            a.decrypt_packet(r["encrypted_sar_proposal"])
        sar = a.vault.decrypt(r["encrypted_sar_proposal"], purpose="sar")
        self.assertFalse(sar["user_approved"])
        self.assertEqual(sar["origin"], "assistant-proposal")

    def test_salt_reuse(self):
        a1 = ChapterAssistant(PASS)
        r1 = a1.create_chapter(brief="one", sources=["s"])
        a2 = ChapterAssistant(PASS, vault_salt_b64=r1["salt_b64"])
        self.assertEqual(a2.vault.salt_b64, r1["salt_b64"])
        r2 = a2.create_chapter(brief="two", sources=["s"])
        self.assertEqual(r1["salt_b64"], r2["salt_b64"])


if __name__ == "__main__":
    unittest.main()
