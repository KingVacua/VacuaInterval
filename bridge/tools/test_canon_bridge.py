"""Tests for the Canon Bridge ledger tool. Standard library only."""

import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import canon_bridge as cb

REPO_ROOT = Path(cb.__file__).resolve().parent.parent.parent


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.ledger = self.root / "ledger.json"
        self.file = self.root / "scene.md"
        self.file.write_text("scene one\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def run_ok(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = cb.main(["--ledger", str(self.ledger), *args])
        self.assertEqual(code, 0, out.getvalue())
        return out.getvalue()

    def run_refused(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = cb.main(["--ledger", str(self.ledger), *args])
        self.assertEqual(code, 1, out.getvalue())
        self.assertIn("refused:", out.getvalue())
        return out.getvalue()

    def lock(self, *extra, repo="canon/scene.md"):
        return self.run_ok("lock", "--artifact", "scene-01", "--file", str(self.file),
                           "--repo-path", repo, *extra)

    def run_failed(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = cb.main(["--ledger", str(self.ledger), *args])
        self.assertEqual(code, 1, out.getvalue())
        return out.getvalue()

    def grant(self):
        return self.run_ok("grant", "--artifact", "scene-01",
                           "--session", "0x" + "ab" * 20, "--ttl-hours", "24")


class TestLock(Base):
    def test_hash(self):
        self.assertEqual(self.run_ok("hash", str(self.file)).strip(), cb.sha256_file(self.file))

    def test_genesis(self):
        record = json.loads(self.lock())
        self.assertEqual(record["revision"], 1)
        self.assertEqual(record["parent_hash"], "0x" + "0" * 64)
        self.assertEqual(record["status"], "OPEN")
        self.assertEqual(record["content_hash"], cb.sha256_file(self.file))

    def test_revision_two_names_parent(self):
        first = json.loads(self.lock())
        self.file.write_text("scene one, revised\n", encoding="utf-8")
        second = json.loads(self.lock())
        self.assertEqual(second["revision"], 2)
        self.assertEqual(second["parent_hash"], first["content_hash"])

    def test_wrong_parent_is_refused(self):
        self.lock()
        self.file.write_text("scene one, revised\n", encoding="utf-8")
        self.run_refused("lock", "--artifact", "scene-01", "--file", str(self.file),
                         "--repo-path", "canon/scene.md", "--revision", "2",
                         "--parent", "0x" + "11" * 32)

    def test_duplicate_content_is_refused(self):
        self.lock()
        self.run_refused("lock", "--artifact", "scene-01", "--file", str(self.file),
                         "--repo-path", "canon/scene.md")

    def test_other_project_is_refused(self):
        self.ledger.write_text(json.dumps({"version": 1, "project": "BOOK-GRAPHIC",
                                           "artifacts": {}}), encoding="utf-8")
        self.run_refused("lock", "--artifact", "scene-01", "--file", str(self.file),
                         "--repo-path", "canon/scene.md")

    def test_path_rules(self):
        for repo in ("../scene.md", "/etc/passwd", "README.md", "canon/../secret.md"):
            with self.subTest(repo=repo):
                out = io.StringIO()
                with redirect_stdout(out), redirect_stderr(out):
                    code = cb.main(["--ledger", str(self.ledger), "lock", "--artifact", "scene-01",
                                    "--file", str(self.file), "--repo-path", repo])
                self.assertEqual(code, 1, out.getvalue())


class TestGrants(Base):
    def test_grant_then_burn(self):
        self.lock()
        grant = json.loads(self.grant())
        self.assertTrue(grant["open"])
        self.assertEqual(grant["status"], "OPEN")
        self.assertEqual(grant["content_hash"], cb.sha256_file(self.file))

        burned = json.loads(self.run_ok("burn", "--grant", grant["grant_id"],
                                        "--proposal-hash", "0x" + "22" * 32))
        self.assertFalse(burned["open"])
        self.assertEqual(burned["proposal_hash"], "0x" + "22" * 32)
        self.run_ok("verify")

    def test_grant_on_retired_is_refused(self):
        self.lock()
        data = json.loads(self.ledger.read_text(encoding="utf-8"))
        data["artifacts"]["scene-01"]["editions"][-1]["status"] = "RETIRED"
        self.ledger.write_text(json.dumps(data), encoding="utf-8")
        self.run_refused("grant", "--artifact", "scene-01", "--session", "0x" + "ab" * 20)

    def test_grant_ttl_ceiling(self):
        self.lock()
        self.run_refused("grant", "--artifact", "scene-01", "--session", "0x" + "ab" * 20,
                         "--ttl-hours", "721")

    def test_burn_unknown_grant(self):
        self.run_refused("burn", "--grant", "0x" + "33" * 32)


class TestVerify(Base):
    def test_verify_detects_file_change(self):
        self.lock()
        self.run_ok("verify")
        self.file.write_text("changed after the record\n", encoding="utf-8")
        out = self.run_failed("verify")
        self.assertIn("file hash changed", out)

    def test_verify_rejects_broken_chain(self):
        self.lock()
        self.file.write_text("scene one, revised\n", encoding="utf-8")
        self.lock()
        data = json.loads(self.ledger.read_text(encoding="utf-8"))
        data["artifacts"]["scene-01"]["editions"][-1]["parent_hash"] = "0x" + "44" * 32
        self.ledger.write_text(json.dumps(data), encoding="utf-8")
        out = self.run_failed("verify")
        self.assertIn("parent hash does not match", out)

    def test_verify_finds_file_by_repository_path(self):
        self.lock()
        data = json.loads(self.ledger.read_text(encoding="utf-8"))
        data["artifacts"]["scene-01"]["editions"][-1]["file"] = str(self.root / "gone" / "scene.md")
        self.ledger.write_text(json.dumps(data), encoding="utf-8")
        tree = self.root / "checkout"
        (tree / "canon").mkdir(parents=True)
        (tree / "canon" / "scene.md").write_text("scene one\n", encoding="utf-8")
        cwd = os.getcwd()
        os.chdir(tree)
        try:
            self.run_ok("verify")
            (tree / "canon" / "scene.md").write_text("scene two\n", encoding="utf-8")
            out = self.run_failed("verify")
        finally:
            os.chdir(cwd)
        self.assertIn("file hash changed", out)

    def test_promote_is_not_a_command(self):
        with self.assertRaises(SystemExit) as raised:
            cb.main(["--ledger", str(self.ledger), "promote", "--artifact", "scene-01"])
        self.assertEqual(raised.exception.code, 2)


SCENE_PATH = "contexts/BOOK-VACUA/scenes/index.md"


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class TestPrePushHook(unittest.TestCase):
    """The local gate must read the refs on stdin and check those commits."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = self.root / "repo"
        (self.repo / "bridge" / "tools").mkdir(parents=True)
        (self.repo / ".githooks").mkdir()
        shutil.copy2(Path(cb.__file__), self.repo / "bridge" / "tools" / "canon_bridge.py")
        shutil.copy2(REPO_ROOT / "bridge" / "tools" / "pre_push_canon.sh",
                     self.repo / "bridge" / "tools" / "pre_push_canon.sh")

        self.scene = self.repo / SCENE_PATH
        self.scene.parent.mkdir(parents=True)
        self.scene.write_text("scene one\n", encoding="utf-8")
        self.ledger = self.repo / "bridge" / "tools" / "ledger.json"
        code = cb.main(["--ledger", str(self.ledger), "lock", "--artifact", "scenes-index",
                        "--file", str(self.scene), "--repo-path", SCENE_PATH])
        self.assertEqual(code, 0)

        self.env = {k: v for k, v in os.environ.items()
                    if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
        self.env.update({
            "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
        })
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "record the scene")

    def tearDown(self):
        self._tmp.cleanup()

    def git(self, *args):
        done = subprocess.run(["git", *args], cwd=self.repo,
                              capture_output=True, text=True, env=self.env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout.strip()

    def head(self):
        return self.git("rev-parse", "HEAD")

    def hook(self, stdin=""):
        return subprocess.run(["sh", "bridge/tools/pre_push_canon.sh"], cwd=self.repo, input=stdin,
                              capture_output=True, text=True, env=self.env)

    def push_line(self, sha):
        return f"refs/heads/main {sha} refs/heads/main {'0' * 40}\n"

    def test_clean_commit_passes(self):
        done = self.hook(self.push_line(self.head()))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("OK:", done.stdout)
        self.assertIn(self.head(), done.stdout)

    def test_reads_the_commit_not_the_disk(self):
        self.scene.write_text("scene one, edited, not committed\n", encoding="utf-8")
        done = self.hook(self.push_line(self.head()))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_changed_scene_in_the_commit_stops_the_push(self):
        self.scene.write_text("scene one, edited\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "edit the scene")
        sha = self.head()
        self.scene.write_text("scene one\n", encoding="utf-8")  # disk looks clean
        done = self.hook(self.push_line(sha))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("file hash changed", done.stderr)
        self.assertIn("push stopped", done.stderr)
        self.assertIn(sha, done.stderr)

    def test_ledger_removed_in_the_commit_stops_the_push(self):
        self.ledger.unlink()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "drop the ledger")
        done = self.hook(self.push_line(self.head()))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("missing at", done.stderr)

    def test_deleted_ref_is_skipped(self):
        done = self.hook(f"(delete) {'0' * 40} refs/heads/old {self.head()}\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_without_stdin_it_checks_head(self):
        done = self.hook("")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("OK:", done.stdout)


if __name__ == "__main__":
    unittest.main()
