import io
import os
import sys
import tarfile
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from gate import runner


def make_tar(path, members):
    with tarfile.open(path, "w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


class ExtractTests(unittest.TestCase):
    def test_single_root_and_traversal_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = Path(tmp) / "g.tgz", Path(tmp) / "b.tgz"
            make_tar(good, {"repo-abc/a.txt": b"hi"})
            make_tar(bad, {"repo-abc/../../evil.txt": b"x"})
            out = Path(tmp) / "out"
            out.mkdir()
            self.assertTrue((runner.extract(good, out) / "a.txt").exists())
            with self.assertRaises(tarfile.FilterError):
                runner.extract(bad, Path(tmp) / "out2")


class CommandTests(unittest.TestCase):
    def run_py(self, code, timeout=5):
        return runner.run_commands(".", [[sys.executable, "-c", code]], timeout)

    def test_pass_fail_timeout(self):
        self.assertEqual(self.run_py("pass"), (True, "1 command(s) passed"))
        ok, msg = self.run_py("raise SystemExit(3)")
        self.assertFalse(ok)
        self.assertIn("failed (3)", msg)
        ok, msg = self.run_py("import time; time.sleep(5)", timeout=1)
        self.assertFalse(ok)
        self.assertTrue(msg.startswith("timeout"))

    def test_secrets_not_inherited(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "x", "GITHUB_WEBHOOK_SECRET": "y"}):
            ok, _ = self.run_py("import os,sys; sys.exit(any(k.startswith('GITHUB') for k in os.environ))")
        self.assertTrue(ok)


class DownloadTests(unittest.TestCase):
    def test_non_https_redirect_refused(self):
        err = urllib.error.HTTPError("u", 302, "Found", {"Location": "http://evil.example/x"}, None)
        opener = mock.Mock()
        opener.open.side_effect = err
        with mock.patch.object(runner.urllib.request, "build_opener", return_value=opener):
            with self.assertRaises(ValueError):
                runner.download_tarball("t", "a/b", "a" * 40, "/tmp/x")


class RequiresTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)

    def test_missing_required_path_is_skipped_not_failed(self):
        ok, msg = runner.run_commands(self.cwd, [
            [sys.executable, "-c", "pass"],
            {"cmd": [sys.executable, "-c", "raise SystemExit(1)"], "requires": "ops/hosted-gate/tests"},
        ], 5)
        self.assertTrue(ok)
        self.assertEqual(msg, "1 command(s) passed, 1 skipped (path absent at this commit)")

    def test_present_required_path_runs_the_command(self):
        (self.cwd / "ops/hosted-gate/tests").mkdir(parents=True)
        entry = {"cmd": [sys.executable, "-c", "raise SystemExit(4)"], "requires": "ops/hosted-gate/tests"}
        ok, msg = runner.run_commands(self.cwd, [entry], 5)
        self.assertFalse(ok)
        self.assertIn("failed (4)", msg)

    def test_bad_entries_are_refused(self):
        for bad in ([], "python", {}, {"cmd": "python"}, {"cmd": []},
                    {"cmd": [sys.executable], "requires": "/etc"},
                    {"cmd": [sys.executable], "requires": "../escape"},
                    {"cmd": [sys.executable], "extra": 1}):
            with self.assertRaises(ValueError):
                runner.run_commands(self.cwd, [bad], 5)


if __name__ == "__main__":
    unittest.main()
