"""Synthetic fixtures test logic, never certify production art."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
import manager


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for name in manager.FILES_REQUIRED:
            (self.root / name).write_text("fixture")
        (self.root / "review.md").write_text("synthetic review, not a real approval")
        self.plan = {"pages": [{
            "id": f"C01-P{i:02d}", "stage": "Script", "depends_on": [],
            "inputs": ["CHAPTER-01-SCRIPT.md"], "gates": {}
        } for i in range(1, 11)]}

    def tearDown(self):
        self.temp.cleanup()

    def pass_gate(self, page, name):
        page["gates"][name] = {
            "status": "PASS", "input_revision": manager.revision(self.root, page),
            "reviewer": "test fixture", "reviewed_at": "2026-01-01T00:00:00+00:00",
            "evidence": {"path": "review.md", "sha256": manager.digest(self.root, "review.md")},
        }

    def report(self):
        return manager.validate(self.root, self.plan)

    def test_structural_pass_is_not_release(self):
        r = self.report()
        self.assertEqual(r["structural_validation"], "PASS")
        self.assertFalse(r["release_ready"])
        self.assertEqual(r["gate_counts"]["NOT_CHECKED"], 80)

    def test_missing_evidence_cannot_pass(self):
        self.plan["pages"][0]["gates"]["story"] = {"status": "PASS"}
        self.assertNotEqual(self.report()["pages"][0]["gates"]["story"]["status"], "PASS")

    def test_hash_matched_review_permits_only_thumbnails(self):
        self.pass_gate(self.plan["pages"][0], "story")
        self.assertEqual(self.report()["pages"][0]["permitted_stage"], "Thumbnails")

    def test_script_edit_stales_review(self):
        self.pass_gate(self.plan["pages"][0], "story")
        (self.root / "CHAPTER-01-SCRIPT.md").write_text("changed")
        self.assertEqual(self.report()["pages"][0]["gates"]["story"]["status"], "STALE")

    def test_evidence_edit_stales_review(self):
        self.pass_gate(self.plan["pages"][0], "story")
        (self.root / "review.md").write_text("changed")
        self.assertEqual(self.report()["pages"][0]["gates"]["story"]["status"], "STALE")

    def test_later_gate_cannot_skip_failed_prerequisite(self):
        self.pass_gate(self.plan["pages"][0], "art")
        self.plan["pages"][0]["gates"]["story"] = {"status": "FAIL"}
        self.assertEqual(self.report()["pages"][0]["permitted_stage"], "Script")

    def test_recorded_art_stage_rejected_without_gates(self):
        self.plan["pages"][0]["stage"] = "Art"
        self.assertEqual(self.report()["structural_validation"], "FAIL")

    def test_unknown_dependency(self):
        self.plan["pages"][0]["depends_on"] = ["C99-P99"]
        self.assertEqual(self.report()["structural_validation"], "FAIL")

    def test_cycle(self):
        self.plan["pages"][0]["depends_on"] = ["C01-P02"]
        self.plan["pages"][1]["depends_on"] = ["C01-P01"]
        self.assertEqual(self.report()["structural_validation"], "FAIL")

    def test_duplicate_page(self):
        self.plan["pages"][1]["id"] = "C01-P01"
        self.assertEqual(self.report()["structural_validation"], "FAIL")

    def test_missing_page(self):
        self.plan["pages"].pop()
        self.assertEqual(self.report()["structural_validation"], "FAIL")

    def test_wip_limit(self):
        for page in self.plan["pages"][:3]:
            page["stage"] = "Art"
        self.assertIn("art/lettering WIP exceeds two pages", self.report()["errors"])

    def test_path_traversal(self):
        with self.assertRaises(ValueError):
            manager.safe_file(self.root, "../outside.txt")

    def test_absolute_path(self):
        with self.assertRaises(ValueError):
            manager.safe_file(self.root, str(self.root / "review.md"))

    def test_lfs_pointer_is_not_an_image(self):
        (self.root / "pointer").write_text("version https://git-lfs.github.com/spec/v1\n")
        with self.assertRaises(ValueError):
            manager.safe_file(self.root, "pointer")

    def test_missing_reviewer(self):
        p = self.plan["pages"][0]
        self.pass_gate(p, "story")
        del p["gates"]["story"]["reviewer"]
        self.assertEqual(self.report()["pages"][0]["gates"]["story"]["status"], "FAIL")

    def test_future_review(self):
        p = self.plan["pages"][0]
        self.pass_gate(p, "story")
        p["gates"]["story"]["reviewed_at"] = "2099-01-01T00:00:00+00:00"
        self.assertEqual(self.report()["pages"][0]["gates"]["story"]["status"], "FAIL")

    def test_release_needs_specific_user_receipt(self):
        p = self.plan["pages"][0]
        self.pass_gate(p, "release")
        self.assertEqual(self.report()["pages"][0]["gates"]["release"]["status"], "FAIL")

    def test_release_receipt_stales_on_art_change(self):
        p = self.plan["pages"][0]
        (self.root / "export.png").write_bytes(b"fixture")
        receipt = {"authority": "Vacua", "approval_reference": "synthetic-test-only",
                   "destination": "test", "artifacts": [
                       {"path": "export.png", "sha256": manager.digest(self.root, "export.png")}]}
        (self.root / "review.md").write_text(json.dumps(receipt))
        self.pass_gate(p, "release")
        self.assertEqual(self.report()["pages"][0]["gates"]["release"]["status"], "PASS")
        (self.root / "export.png").write_bytes(b"changed")
        self.assertEqual(self.report()["pages"][0]["gates"]["release"]["status"], "STALE")

    def test_missing_script_dependency(self):
        self.plan["pages"][0]["inputs"] = ["review.md"]
        self.assertEqual(self.report()["structural_validation"], "FAIL")


if __name__ == "__main__":
    unittest.main()
