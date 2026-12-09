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


def split_entry(entry):
    """Return (argv, requires) for one configured command.

    A plain list of strings is an unconditional command. A mapping may add "requires": a path
    relative to the checkout that must exist before the command means anything. Older commits
    that predate that path are not judged by it.
    """
    if isinstance(entry, dict):
        if set(entry) - {"cmd", "requires"}:
            raise ValueError("unknown command key")
        cmd, requires = entry.get("cmd"), entry.get("requires", "")
        if (not isinstance(cmd, list) or not cmd or not all(isinstance(a, str) for a in cmd)
                or not isinstance(requires, str)):
            raise ValueError("invalid command entry")
        if requires and (os.path.isabs(requires) or ".." in Path(requires).parts):
            raise ValueError("invalid requires path")
        return cmd, requires
    if not isinstance(entry, list) or not entry or not all(isinstance(a, str) for a in entry):
        raise ValueError("invalid command")
    return entry, ""


def run_commands(cwd, commands, timeout):
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"}
    ran = skipped = 0
    for entry in commands:
        cmd, requires = split_entry(entry)
        label = " ".join(cmd)[:90]
        if requires and not (Path(cwd) / requires).exists():
            skipped += 1  # this commit predates the path: nothing to run, nothing to judge
            continue
        try:
            res = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, f"timeout: {label}"
        if res.returncode != 0:
            return False, f"failed ({res.returncode}): {label}"
        ran += 1
    text = f"{ran} command(s) passed"
    if skipped:
        text += f", {skipped} skipped (path absent at this commit)"
    return True, text


def run_gate(token, repo, sha, commands, timeout):
    with tempfile.TemporaryDirectory() as tmp:
        archive, src = Path(tmp) / "src.tar.gz", Path(tmp) / "src"
        src.mkdir()
        download_tarball(token, repo, sha, archive)
        return run_commands(extract(archive, src), commands, timeout)
