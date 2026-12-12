"""Read the test commands a workflow file contains.

Pure text work: no repository access. The path check uses these readers, and
the tests can call them on small strings.
"""
from __future__ import annotations
import re
import shlex
from typing import List, Tuple

DISCOVER = re.compile(r"unittest\s+discover\b([^\n|&;]*)")
PYTEST = re.compile(r"(?:^|[\s/])pytest\b([^\n|&;]*)")
QUOTES = "'\""
HINT = re.compile(r"(?:-m\s+unittest\b|\bpytest\b)")
VALUED = {"-k", "-m", "-c", "-o", "-p", "-n", "-r", "--maxfail", "--tb", "--rootdir",
          "--junitxml", "--junit-xml", "--ignore", "--deselect", "--cov", "--cov-report",
          "--durations", "--basetemp"}


def unquote(token: str) -> str:
    return token.strip().strip(QUOTES)


def discover_runs(text: str) -> List[Tuple[str, str]]:
    """(folder, file pattern) for every unittest discover run."""
    runs = []
    for match in DISCOVER.finditer(text):
        tail = match.group(1)
        start = re.search(r"-s\s+(\S+)", tail)
        pattern = re.search(r"-p\s+(\S+)", tail)
        runs.append((unquote(start.group(1)) if start else ".",
                     unquote(pattern.group(1)) if pattern else "test*.py"))
    return runs


def pytest_targets(text: str) -> List[List[str]]:
    """Target paths for every pytest run. No target means the whole tree."""
    runs = []
    for match in PYTEST.finditer(text):
        try:
            tokens = shlex.split(match.group(1))
        except ValueError:
            tokens = match.group(1).split()
        targets, skip = [], False
        for token in tokens:
            if skip:
                skip = False
                continue
            if token.startswith("-"):
                skip = token.split("=")[0] in VALUED and "=" not in token
                continue
            targets.append(token.split("::")[0])
        runs.append(targets or ["."])
    return runs


def unread(text: str) -> List[str]:
    """Lines that look like a test command but that this reader cannot parse.

    A command it cannot read is a command it cannot check, so it is reported.
    """
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not HINT.search(line) or line.startswith("#"):
            continue
        if not discover_runs(line) and not pytest_targets(line):
            out.append(line[:120])
    return out
