"""Tests for the canon gate's refusals: a missing ledger, a hostile uri, bad JSON."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from bridge.tools import canon_bridge as cb

SESSION = "0x" + "ab" * 20


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cb.main(argv)
    return code, out.getvalue() + err.getvalue()


def make_ledger(tmp, artifacts):
    path = Path(tmp) / "ledger.json"
    path.write_text(json.dumps({"version": 1, "project": "BOOK-VACUA", "artifacts": artifacts}))
    return path


def edition(uri, content_hash, revision=1, parent=None):
    return {
        "revision": revision,
        "content_hash": content_hash,
        "parent_hash": parent or "0x" + "0" * 64,
        "status": "OPEN",
        "uri": uri,
        "file": uri,
        "recorded_at": "2026-12-14T00:00:00+00:00",
    }


class GateRefusalTests(unittest.TestCase):
    def test_missing_ledger_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = run(["--ledger", str(Path(tmp) / "none.json"), "verify"])
        self.assertEqual(code, 1)
        self.assertIn("ledger not found", text)

    def test_empty_ledger_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = make_ledger(tmp, {})
            code, text = run(["--ledger", str(path), "verify"])
        self.assertEqual(code, 1)
        self.assertIn("no artifacts", text)

    def test_absolute_uri_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = make_ledger(tmp, {"a": {"editions": [edition("/etc/hostname", "0x" + "1" * 64)], "grants": []}})
            code, text = run(["--ledger", str(path), "verify"])
        self.assertEqual(code, 1)
        self.assertIn("refused", text)

    def test_dotdot_uri_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = make_ledger(tmp, {"a": {"editions": [edition("canon/../../x.md", "0x" + "1" * 64)], "grants": []}})
            code, text = run(["--ledger", str(path), "verify"])
        self.assertEqual(code, 1)
        self.assertIn("refused", text)

    def test_file_above_the_root_is_not_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            (root / "canon").mkdir(parents=True)
            outer = Path(tmp) / "canon"
            outer.mkdir()
            (outer / "a.md").write_text("outside\n")
            digest = cb.sha256_file(outer / "a.md")
            path = make_ledger(root, {"a": {"editions": [edition("canon/a.md", digest)], "grants": []}})
            code, text = run(["--ledger", str(path), "verify"])
        self.assertEqual(code, 1)
        self.assertIn("file missing", text)

    def test_corrupt_json_is_refused_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            path.write_text("{not json")
            code, text = run(["--ledger", str(path), "verify"])
        self.assertEqual(code, 1)
        self.assertIn("refused", text)
        self.assertNotIn("Traceback", text)

    def test_tampered_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "canon").mkdir()
            target = Path(tmp) / "canon" / "a.md"
            target.write_text("one\n")
            digest = cb.sha256_file(target)
            path = make_ledger(tmp, {"a": {"editions": [edition("canon/a.md", digest)], "grants": []}})
            self.assertEqual(run(["--ledger", str(path), "verify"])[0], 0)
            target.write_text("two\n")
            self.assertEqual(run(["--ledger", str(path), "verify"])[0], 1)


class LockAfterGrantTests(unittest.TestCase):
    def test_new_revision_does_not_break_an_open_grant(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "canon").mkdir()
            ledger = Path(tmp) / "ledger.json"
            source = Path(tmp) / "canon" / "a.md"
            source.write_text("one\n")
            self.assertEqual(run(["--ledger", str(ledger), "lock", "--artifact", "a",
                                  "--file", str(source), "--repo-path", "canon/a.md"])[0], 0)
            self.assertEqual(run(["--ledger", str(ledger), "grant", "--artifact", "a",
                                  "--session", SESSION])[0], 0)
            source.write_text("two\n")
            self.assertEqual(run(["--ledger", str(ledger), "lock", "--artifact", "a",
                                  "--file", str(source), "--repo-path", "canon/a.md"])[0], 0)
            code, text = run(["--ledger", str(ledger), "verify"])
            self.assertEqual(code, 0, text)

    def test_lock_stores_a_repository_relative_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "canon").mkdir()
            ledger = Path(tmp) / "ledger.json"
            source = Path(tmp) / "canon" / "a.md"
            source.write_text("one\n")
            self.assertEqual(run(["--ledger", str(ledger), "lock", "--artifact", "a",
                                  "--file", str(source), "--repo-path", "canon/a.md"])[0], 0)
            record = json.loads(ledger.read_text())["artifacts"]["a"]["editions"][0]
            self.assertEqual(record["file"], "canon/a.md")
            self.assertFalse(os.path.isabs(record["file"]))


if __name__ == "__main__":
    unittest.main()
