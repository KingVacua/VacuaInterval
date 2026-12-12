"""Tests for the doc guard: it must catch a dropped section, not noise."""
import unittest

from world.doc_guard import compare, headings


class DocGuardTests(unittest.TestCase):
    OLD = "# Title\n\n## What it does\n- a\n- b\n\n## Limits\n- x\n"
    NEW = "# Title\n\n## What it does\n- a\n- b\n\n## Limits\n- x\n- y\n"

    def test_headings_in_order(self):
        self.assertEqual(headings(self.OLD), ["# Title", "## What it does", "## Limits"])

    def test_same_shape_passes(self):
        self.assertTrue(compare(self.OLD, self.NEW)["ok"])

    def test_dropped_section_warns(self):
        short = "# Title\n\n## What it does\n- a\n"
        r = compare(self.OLD, short)
        self.assertFalse(r["ok"])
        self.assertIn("## Limits", r["dropped_headings"])

    def test_heavy_shrink_warns(self):
        r = compare(self.OLD * 20, self.OLD)
        self.assertFalse(r["ok"])
        self.assertLess(r["ratio"], 0.6)
        self.assertTrue(any("of its previous size" in w for w in r["warnings"]))

    def test_growth_passes(self):
        r = compare(self.NEW, self.NEW + "\n## New section\n- z\n")
        self.assertTrue(r["ok"])
        self.assertGreater(r["ratio"], 1.0)

    def test_empty_old_document_passes(self):
        self.assertTrue(compare("", "# First draft\n")["ok"])


class MenuTests(unittest.TestCase):
    """The command line and the git reader must work on a real repository."""

    def sh(self, cwd, *args):
        import subprocess
        return subprocess.run(["git", *args], cwd=cwd, check=True,
                              capture_output=True, text=True).stdout.strip()

    def repo(self):
        import tempfile
        from pathlib import Path
        d = tempfile.mkdtemp()
        self.sh(d, "init", "-q")
        self.sh(d, "config", "user.email", "t@example.com")
        self.sh(d, "config", "user.name", "t")
        (Path(d) / "guide.md").write_text("# Title\n\n## A\n- one\n\n## B\n- two\n", encoding="utf-8")
        self.sh(d, "add", ".")
        self.sh(d, "commit", "-q", "-m", "one")
        base = self.sh(d, "rev-parse", "HEAD")
        (Path(d) / "guide.md").write_text("# Title\n\n## A\n- one\n", encoding="utf-8")
        (Path(d) / "notes.md").write_text("# Notes\n- x\n", encoding="utf-8")
        self.sh(d, "add", ".")
        self.sh(d, "commit", "-q", "-m", "two")
        head = self.sh(d, "rev-parse", "HEAD")
        return d, base, head

    def test_changed_docs_lists_markdown_only(self):
        from world.doc_guard import changed_docs
        d, base, head = self.repo()
        self.assertEqual(sorted(changed_docs(d, base, head)), ["guide.md", "notes.md"])

    def test_changed_docs_without_range_is_empty(self):
        from world.doc_guard import changed_docs
        self.assertEqual(changed_docs(".", "", ""), [])
        self.assertEqual(changed_docs(".", "0" * 40, "0" * 40), [])

    def test_changed_docs_survives_a_revision_it_cannot_read(self):
        from world.doc_guard import changed_docs
        d, base, _ = self.repo()
        self.assertEqual(changed_docs(d, base, "1" * 40), [])

    def test_check_repo_reports_the_dropped_section(self):
        from world.doc_guard import check_repo
        d, base, head = self.repo()
        out = {r["path"]: r for r in check_repo(d, base, head)}
        self.assertFalse(out["guide.md"]["ok"])
        self.assertIn("## B", out["guide.md"]["dropped_headings"])
        # a file that did not exist before has nothing to compare with
        self.assertNotIn("notes.md", out)

    def test_missing_revision_is_skipped(self):
        from world.doc_guard import check_repo
        d, base, _ = self.repo()
        self.assertEqual(check_repo(d, base, "0" * 40), [])

    def test_main_prints_and_returns_zero(self):
        import io
        from contextlib import redirect_stdout
        from world.doc_guard import main
        d, base, head = self.repo()
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--repo", d, "--base", base, "--head", head])
        self.assertEqual(code, 0)
        text = buf.getvalue()
        self.assertIn("guide.md", text)
        self.assertIn("doc guard checked", text)

    def test_main_keeps_a_bad_range_quiet(self):
        import io
        from contextlib import redirect_stdout
        from world.doc_guard import main
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--repo", "/tmp", "--base", "0" * 40, "--head", "1" * 40])
        self.assertEqual(code, 0)
        self.assertIn("doc guard checked 0 changed document(s)", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
