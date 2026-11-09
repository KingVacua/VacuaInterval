"""Synthetic boundary tests; no external services, canon or live story state."""
from copy import deepcopy
import json
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from world.art import ART_STYLE, ArtDirection, DEFAULT_DESIGNS, scene_spec_from_chapter
from world.assistant import ChapterAssistant, detect_entities
from world.crypto import StoryVault
from world.production import (
    ProductionError, affected_panels, attach_draft, capture_sources, digest,
    ingest_feedback, prepare, register_asset, render_handoff, save_output, source_drift,
)


class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.path = "projects/BOOK-VACUA/SOURCE.md"
        p = self.root / self.path
        p.parent.mkdir(parents=True)
        p.write_text("Source fixture. Ordinary work. UNKNOWN fatigue.\n")
        self.git("add", ".")
        self.commit()
        self.sha = self.git("rev-parse", "HEAD").strip()
        self.request = {
            "chapter_id": "E001-SAMPLE", "title": "Sample", "brief": "Draft ordinary work.",
            "anchor": "before-capture; exact time UNKNOWN", "source_commit": self.sha,
            "sources": [{"id": "work", "path": self.path, "quote": "Ordinary work."}],
            "open_questions": ["Fatigue remains UNKNOWN."],
            "incoming_state": {"vacua": {"wardrobe": "UNKNOWN", "knowledge": "UNKNOWN"}},
        }
        self.bundle = prepare(self.root, self.request)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       stderr=subprocess.DEVNULL).decode()

    def commit(self):
        self.git("-c", "user.name=Synthetic fixture", "-c",
                 "user.email=fixture@example.invalid", "commit", "-qm", "fixture")

    def panel(self, pid="P01", deps=None):
        return {
            "id": pid, "page": 1, "description": "OPEN proposed work moment.",
            "entities": ["vacua"], "source_refs": ["work"], "depends_on": deps or [],
            "setting": "UNKNOWN exact construction site; no identifying landmarks.",
            "composition": "Object insert; face out of frame.",
            "lighting": "Approximate daylight; no claim of precise solar geometry.",
            "continuity": "No injuries, powers or new knowledge shown.",
            "reference_use": "No likeness is depicted in this object-only insert.",
            "lettering": [], "unknowns": [], "state_changes": [],
        }

    def draft(self, panels=None):
        return {"package_id": self.bundle["package_id"], "prose": "OPEN prose proposal.",
                "source_refs": ["work"], "panels": panels or [self.panel()]}

    def feedback(self, bundle=None):
        b = bundle or self.bundle
        return {"id": "F001", "package_id": b["package_id"], "base_digest": digest(b),
                "kind": "story_revision", "target": "chapter",
                "note": "Revisit this draft.", "source_refs": ["work"]}

    def test_source_commit_and_quote_are_real(self):
        s = self.bundle["sources"]["work"]
        self.assertEqual(s["commit"], self.sha)
        self.assertEqual(s["quote_start_line"], 1)
        self.assertEqual(len(s["blob"]), 40)

    def test_no_canon_or_time_mutation(self):
        before = self.git("status", "--porcelain")
        b = attach_draft(self.bundle, self.draft())
        self.assertEqual(before, self.git("status", "--porcelain"))
        self.assertEqual(b["status"], "OPEN")
        self.assertFalse(b["story_time_advanced"])
        self.assertFalse(b["publication_ready"])
        self.assertFalse(b["user_approved"])

    def test_missing_quote_rejected(self):
        r = deepcopy(self.request)
        r["sources"][0]["quote"] = "Invented source."
        with self.assertRaises(ProductionError):
            prepare(self.root, r)

    def test_traversal_and_other_project_rejected(self):
        for path in ("../outside.md", "/etc/passwd", "projects/OTHER/SOURCE.md",
                     "projects/BOOK-VACUA/../../SOURCE.md"):
            with self.subTest(path=path), self.assertRaises(ProductionError):
                capture_sources(self.root, self.sha, [{"id": "x", "path": path, "quote": "x"}])

    def test_symlink_source_rejected(self):
        link = self.root / "projects/BOOK-VACUA/LINK.md"
        link.symlink_to("SOURCE.md")
        self.git("add", ".")
        self.commit()
        with self.assertRaises(ProductionError):
            capture_sources(self.root, self.git("rev-parse", "HEAD").strip(),
                            [{"id": "x", "path": str(link.relative_to(self.root)), "quote": "x"}])

    def test_source_drift_detected(self):
        (self.root / self.path).write_text("Changed source.")
        self.git("add", ".")
        self.commit()
        self.assertEqual(source_drift(self.root, self.bundle,
                                     self.git("rev-parse", "HEAD").strip()), ["work"])

    def test_source_captured_from_commit_not_dirty_tree(self):
        (self.root / self.path).write_text("Dirty replacement.")
        self.assertEqual(prepare(self.root, self.request)["sources"], self.bundle["sources"])

    def test_brain_cannot_export_another_project_or_law_as_story(self):
        p = self.root / "canon/BRAIN.md"
        p.parent.mkdir()
        p.write_text("# BRAIN\n## Law\nRule\n## BOOK-VACUA\nPainterly direction.\n"
                     "## OTHER\nSecret other project.\n")
        self.git("add", ".")
        self.commit()
        sha = self.git("rev-parse", "HEAD").strip()
        good = [{"id": "style", "path": "canon/BRAIN.md", "quote": "Painterly direction."}]
        self.assertEqual(capture_sources(self.root, sha, good)["style"]["quote"], "Painterly direction.")
        for quote in ("Secret other project.", "Rule"):
            with self.assertRaises(ProductionError):
                capture_sources(self.root, sha, [dict(good[0], quote=quote)])

    def test_draft_must_have_right_package(self):
        d = self.draft()
        d["package_id"] = "other"
        with self.assertRaises(ProductionError):
            attach_draft(self.bundle, d)

    def test_unknown_source_cannot_bind_art(self):
        d = self.draft()
        d["panels"][0]["source_refs"] = ["invented"]
        with self.assertRaises(ProductionError):
            attach_draft(self.bundle, d)

    def test_dag_cycle_forward_and_duplicate_denied(self):
        for panels in ([self.panel("A", ["B"]), self.panel("B", ["A"])],
                       [self.panel("A"), self.panel("A")]):
            with self.assertRaises(ProductionError):
                attach_draft(self.bundle, self.draft(panels))

    def test_dag_propagates_only_downstream(self):
        panels = [self.panel("A"), self.panel("B", ["A"]), self.panel("C")]
        b = attach_draft(self.bundle, self.draft(panels))
        self.assertEqual(affected_panels(b, changed_panels=["A"]), ["A", "B"])
        self.assertEqual(affected_panels(b, changed_sources=["work"]), ["A", "B", "C"])

    def test_unknowns_block_art_not_filled(self):
        p = self.panel()
        p["unknowns"] = ["Need approved face reference."]
        b = attach_draft(self.bundle, self.draft([p]))
        self.assertEqual(b["art_jobs"][0]["state"], "BLOCKED")
        self.assertEqual(b["art_jobs"][0]["quality"], "NOT_INSPECTED")

    def test_prompt_hash_binds_actual_prompt_bytes(self):
        b = attach_draft(self.bundle, self.draft())
        job = b["art_jobs"][0]
        self.assertEqual(job["prompt_sha256"], hashlib.sha256(job["prompt"].encode()).hexdigest())

    def test_proposed_state_has_before_after_cause(self):
        p = self.panel()
        p["state_changes"] = [{"entity": "vacua", "field": "wardrobe", "before": "UNKNOWN",
                              "after": "PROPOSED workwear", "cause": "Explicit draft alternative",
                              "source_refs": ["work"]}]
        b = attach_draft(self.bundle, self.draft([p]))
        self.assertEqual(b["outgoing_state_proposal"]["vacua"]["wardrobe"], "PROPOSED workwear")
        self.assertEqual(self.bundle["incoming_state"]["vacua"]["wardrobe"], "UNKNOWN")

    def test_stale_state_rejected(self):
        p = self.panel()
        p["state_changes"] = [{"entity": "vacua", "field": "wardrobe", "before": "invented",
                              "after": "x", "cause": "y", "source_refs": ["work"]}]
        with self.assertRaises(ProductionError):
            attach_draft(self.bundle, self.draft([p]))

    def test_feedback_is_idempotent(self):
        f = self.feedback()
        b = ingest_feedback(self.bundle, f)
        again = ingest_feedback(b, f)
        self.assertEqual(digest(b), digest(again))
        self.assertFalse(b["feedback"][0]["applied_to_story"])

    def test_feedback_collision_and_stale_base_rejected(self):
        f = self.feedback()
        b = ingest_feedback(self.bundle, f)
        f["note"] = "Different bytes, same ID."
        with self.assertRaises(ProductionError):
            ingest_feedback(b, f)
        f["id"] = "F002"
        with self.assertRaises(ProductionError):
            ingest_feedback(b, f)

    def test_feedback_cannot_grant_authority(self):
        for field, value in (("status", "LOCKED"), ("user_approved", True), ("command", "rm -rf")):
            f = self.feedback()
            f[field] = value
            with self.assertRaises(ProductionError):
                ingest_feedback(self.bundle, f)

    def test_feedback_routes_and_targets_checked(self):
        for key, value in (("package_id", "other"), ("target", "../BRAIN.md"),
                           ("kind", "approval"), ("source_refs", ["unknown"])):
            f = self.feedback()
            f[key] = value
            with self.assertRaises(ProductionError):
                ingest_feedback(self.bundle, f)

    def test_revision_flags_downstream_art(self):
        b = attach_draft(self.bundle, self.draft([self.panel("A"), self.panel("B", ["A"])]))
        f = self.feedback(b)
        f["target"] = "A"
        out = ingest_feedback(b, f)
        self.assertTrue(all(j["state"] == "REVISION_REQUIRED" for j in out["art_jobs"]))
        self.assertEqual(out["draft"], b["draft"])

    def test_plaintext_is_explicit(self):
        out = save_output(self.bundle, self.root / "private")
        self.assertFalse((out / "PERPLEXITY-HANDOFF.md").exists())
        h = render_handoff(self.bundle)
        self.assertIn("not end-to-end encrypted", h)
        self.assertIn(self.sha, h)

    def test_portable_encrypted_roundtrip(self):
        out = save_output(self.bundle, self.root / "sealed", passphrase="synthetic-test-only")
        enc = json.loads((out / "production.encrypted.json").read_text())
        import base64
        vault = StoryVault("synthetic-test-only", base64.b64decode(enc["salt_b64"]))
        self.assertEqual(vault.decrypt(enc["ciphertext"]), self.bundle)
        self.assertFalse((out / "production.json").exists())

    def test_no_overwrite_or_symlink_output(self):
        save_output(self.bundle, self.root / "one")
        with self.assertRaises(ProductionError):
            save_output(self.bundle, self.root / "one")
        (self.root / "link").symlink_to(self.root / "one")
        with self.assertRaises(ProductionError):
            save_output(self.bundle, self.root / "link/child")

    def test_asset_records_exact_file_not_image_quality_claim(self):
        b = attach_draft(self.bundle, self.draft())
        image = self.root / "fixture.png"
        image.write_bytes(b"\x89PNG\r\n\x1a\nsynthetic-not-a-real-render")
        checks = {k: "NOT_CHECKED" for k in
                  ("composition", "continuity", "style", "likeness", "lettering", "mobile")}
        out = register_asset(b, "P01", image, reviewer_note="Fixture only.", checks=checks)
        self.assertEqual(out["assets"][0]["quality"], "REVIEW_INCOMPLETE")
        self.assertFalse(out["assets"][0]["authenticated_approval"])

    def test_blocked_or_symlink_asset_rejected(self):
        image = self.root / "fixture.png"
        image.write_bytes(b"\x89PNG\r\n\x1a\nfixture")
        link = self.root / "link.png"
        link.symlink_to(image)
        b = attach_draft(self.bundle, self.draft())
        checks = {k: "NOT_CHECKED" for k in
                  ("composition", "continuity", "style", "likeness", "lettering", "mobile")}
        with self.assertRaises(ProductionError):
            register_asset(b, "P01", link, reviewer_note="x", checks=checks)

    def test_style_does_not_share_mutable_palette(self):
        d = ArtDirection()
        d.style["color_palette"]["primary"] = "changed"
        self.assertNotEqual(ART_STYLE["color_palette"]["primary"], "changed")
        self.assertIn("painterly", ART_STYLE["line_quality"])
        self.assertNotIn("dark hair", DEFAULT_DESIGNS[0].physical)

    def test_legacy_scene_ids_do_not_collide(self):
        a = {"brief": "one", "tick": 0, "chapter_structure": {"beats": [{}]}}
        b = {"brief": "two", "tick": 0, "chapter_structure": {"beats": [{}]}}
        self.assertNotEqual(scene_spec_from_chapter(a, ArtDirection())[0].scene_id,
                            scene_spec_from_chapter(b, ArtDirection())[0].scene_id)

    def test_entity_detection_not_substring(self):
        self.assertEqual(detect_entities("nephralgia"), ["vacua"])

    def test_legacy_assistant_default_does_not_advance_tick(self):
        a = ChapterAssistant("synthetic-test-only")
        result = a.create_chapter("Vacua at work", ["fixture"])
        packet = a.decrypt_packet(result["encrypted_packet"])
        self.assertEqual(packet["tick"], 0)
        self.assertTrue(packet["simulation_only"])
        self.assertFalse(packet["story_time_advanced"])


if __name__ == "__main__":
    unittest.main()
