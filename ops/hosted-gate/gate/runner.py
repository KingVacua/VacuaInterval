"""Fetch a commit tarball and run server-configured commands against it."""
import os
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
MAX_ARCHIVE = 50 * 1024 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download_tarball(token, repo, sha, dest):
    req = urllib.request.Request(f"{API}/repos/{repo}/tarball/{sha}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "vacua-hosted-gate"})
    try:
        urllib.request.build_opener(_NoRedirect).open(req, timeout=30)
        raise RuntimeError("expected a redirect to the archive")
    except urllib.error.HTTPError as err:
        if err.code not in (301, 302, 307):
            raise
        location = err.headers["Location"]
    if not location.startswith("https://"):
        raise ValueError("unsafe archive location")
    total = 0
    with urllib.request.urlopen(location, timeout=60) as resp, open(dest, "wb") as out:
        while chunk := resp.read(65536):  # signed URL: token is not forwarded
            total += len(chunk)
            if total > MAX_ARCHIVE:
                raise ValueError("archive too large")
            out.write(chunk)


def extract(archive, dest):
    with tarfile.open(archive) as tar:
        tar.extractall(dest, filter="data")  # blocks traversal, links, special files
    roots = [p for p in Path(dest).iterdir() if p.is_dir()]
    if len(roots) != 1:
        raise ValueError("unexpected archive layout")
    return roots[0]


def run_commands(cwd, commands, timeout):
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"}
    for cmd in commands:
        label = " ".join(cmd)[:90]
        try:
            res = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, f"timeout: {label}"
        if res.returncode != 0:
            return False, f"failed ({res.returncode}): {label}"
    return True, f"{len(commands)} command(s) passed"


def run_gate(token, repo, sha, commands, timeout):
    with tempfile.TemporaryDirectory() as tmp:
        archive, src = Path(tmp) / "src.tar.gz", Path(tmp) / "src"
        src.mkdir()
        download_tarball(token, repo, sha, archive)
        return run_commands(extract(archive, src), commands, timeout)
