"""Art pipeline tests: concurrent chapter + art production."""
import unittest
from world.art import (ART_STYLE, ArtDirection, ArtPipeline, CharacterDesign,
                        DEFAULT_DESIGNS, SceneArtSpec, concurrent_chapter_and_art,
                        generate_image_prompt, scene_spec_from_chapter)


PASS = "test-passphrase-123"


class ArtTests(unittest.TestCase):
    def test_art_style_defined(self):
        self.assertIn("medium", ART_STYLE)
        self.assertIn("color_palette", ART_STYLE)
        self.assertIn("mood", ART_STYLE)

    def test_default_designs_exist(self):
        ids = [d.character_id for d in DEFAULT_DESIGNS]
        self.assertIn("vacua", ids)
        self.assertIn("rhoric", ids)
        self.assertIn("helena", ids)
        self.assertIn("nephra", ids)

    def test_register_and_get_design(self):
        d = ArtDirection()
        cd = CharacterDesign(character_id="test", physical="x")
        d.register_design(cd)
        self.assertEqual(d.get_design("test"), cd)
        self.assertIsNone(d.get_design("missing"))

    def test_image_prompt_generation(self):
        d = ArtDirection()
        for cd in DEFAULT_DESIGNS:
            d.register_design(cd)
        spec = SceneArtSpec(scene_id="s1", location="restaurant", time_of_day="dusk",
                             characters_present=["vacua", "rhoric"],
                             composition="wide shot", key_action="Vacua tends bar",
                             mood="weary warmth")
        prompt = generate_image_prompt(spec, d)
        self.assertIn("graphic novel", prompt)
        self.assertIn("restaurant", prompt)
        self.assertIn("vacua", prompt)
        self.assertIn("rhoric", prompt)
        self.assertIn("dusk", prompt)

    def test_scene_specs_from_chapter(self):
        d = ArtDirection()
        for cd in DEFAULT_DESIGNS:
            d.register_design(cd)
        packet = {"chapter_structure": {"beats": [
            {"entities": ["vacua"], "description": "Vacua works"},
            {"entities": ["rhoric"], "description": "Rhoric rests"},
        ]}, "tick": 5}
        specs = scene_spec_from_chapter(packet, d)
        self.assertEqual(len(specs), 2)
        self.assertEqual(specs[0].characters_present, ["vacua"])
        self.assertTrue(any("vacua:" in n for s in specs for n in s.continuity_notes))

    def test_art_pipeline_encrypted(self):
        p = ArtPipeline(PASS)
        packet = {"chapter_structure": {"beats": [
            {"entities": ["vacua"], "description": "x"}]}, "tick": 1}
        r = p.produce_art_for_chapter(packet)
        self.assertEqual(r["status"], "OPEN_ART_PROPOSAL_ENCRYPTED")
        self.assertGreaterEqual(r["num_scenes"], 1)
        self.assertTrue(r["encrypted_art_package"])

    def test_art_decrypt_roundtrip(self):
        p = ArtPipeline(PASS)
        packet = {"chapter_structure": {"beats": [
            {"entities": ["vacua", "helena"], "description": "meeting"}]}, "tick": 2}
        r = p.produce_art_for_chapter(packet)
        art = p.decrypt_art(r["encrypted_art_package"])
        self.assertEqual(art["schema"], "BOOK-VACUA-ART-PACKAGE/1")
        self.assertIn("image_prompts", art)
        self.assertIn("vacua", art["character_designs"])

    def test_wrong_passphrase_cannot_decrypt_art(self):
        p1 = ArtPipeline(PASS)
        packet = {"chapter_structure": {"beats": [{"entities": ["vacua"], "description": "x"}]}, "tick": 1}
        r = p1.produce_art_for_chapter(packet)
        p2 = ArtPipeline("wrong-pass-99999")
        with self.assertRaises(Exception):
            p2.decrypt_art(r["encrypted_art_package"])

    def test_concurrent_chapter_and_art(self):
        r = concurrent_chapter_and_art(PASS, "Vacua and Rhoric rest at the restaurant", ["src"])
        self.assertFalse(r["concurrent"])
        self.assertTrue(r["coupled"])
        self.assertEqual(r["chapter"]["status"], "OPEN_PROPOSAL_ENCRYPTED")
        self.assertEqual(r["art"]["status"], "OPEN_ART_PROPOSAL_ENCRYPTED")
        self.assertGreaterEqual(r["art"]["num_scenes"], 1)

    def test_art_package_has_character_designs(self):
        p = ArtPipeline(PASS)
        packet = {"chapter_structure": {"beats": [
            {"entities": ["vacua", "rhoric", "helena", "nephra"], "description": "all"}]}, "tick": 1}
        r = p.produce_art_for_chapter(packet)
        art = p.decrypt_art(r["encrypted_art_package"])
        for cid in ("vacua", "rhoric", "helena", "nephra"):
            self.assertIn(cid, art["character_designs"])


if __name__ == "__main__":
    unittest.main()
