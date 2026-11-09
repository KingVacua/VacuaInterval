"""Storyflow drivers: storage adapters.

The same kernel code runs against three drivers:
  LocalFS  - tests and single-checkout use
  GitFS    - real cross-session transport: a branch checkout, committed pushes
  (remote) - future: GitHub contents API without a checkout

All writes are atomic (temp file + rename), which is what makes the
append-only inbox safe to read concurrently: a reader either sees the whole
file or no file, never a torn one.
"""
from __future__ import annotations

import os
import subprocess
from typing import List


class LocalFS:
    """Filesystem driver over a root directory."""

    def __init__(self, root: str = "."):
        self.root = root

    def _path(self, path: str) -> str:
        root = os.path.abspath(self.root)
        full = os.path.abspath(os.path.join(self.root, path))
        if full != root and not full.startswith(root + os.sep):
            raise ValueError(f"path escapes driver root: {path!r}")
        return full

    def exists(self, path: str) -> bool:
        return os.path.exists(self._path(path))

    def read(self, path: str) -> str:
        with open(self._path(path), "r", encoding="utf-8") as fh:
            return fh.read()

    def list_dir(self, path: str) -> List[str]:
        full = self._path(path)
        if not os.path.isdir(full):
            return []
        names = sorted(os.listdir(full))
        return [n for n in names if not n.startswith(".")]

    def mtime(self, path: str) -> float:
        return os.path.getmtime(self._path(path))

    def write_atomic(self, path: str, content: str) -> None:
        full = self._path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        tmp = f"{full}.tmp.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, full)


class GitFS(LocalFS):
    """A checkout-based driver. Writes land in the worktree; committing is
    the caller's decision (the integrator never commits mid-run)."""

    def __init__(self, root: str):
        super().__init__(root)
        git = os.path.join(root, ".git")
        if not os.path.exists(git):
            raise ValueError(f"{root} is not a git checkout")

    def git(self, *args: str) -> str:
        out = subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True
        )
        if out.returncode != 0:
            raise RuntimeError(out.stderr.strip())
        return out.stdout
