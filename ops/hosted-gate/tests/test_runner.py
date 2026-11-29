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


if __name__ == "__main__":
    unittest.main()
