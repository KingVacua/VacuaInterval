"""Run the BOOK-VACUA world tests and hold the coverage floor.

The free hosted gate calls this one file, so the check lives in version control
and a person can read it and run it by hand:

    python ops/hosted-gate/checks/world.py

Exit code 0 means the tests passed and the total is at or above the floor.
Any other code is the failing step's own code, passed through unchanged.
"""
from __future__ import annotations
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "projects" / "BOOK-VACUA"
GATE = PACKAGE / "world" / "coverage_gate.py"


def _run(argv, cwd):
    print("+ " + " ".join(str(part) for part in argv), flush=True)
    return subprocess.run([str(part) for part in argv], cwd=str(cwd)).returncode


def test_command():
    return [sys.executable, "-m", "coverage", "run", "--source=world", "-m", "unittest",
            "discover", "-s", "world", "-p", "test_*.py", "-t", "."]


def total_command():
    return [sys.executable, "-m", "coverage", "report", "--omit=world/test_*", "--format=total"]


def coverage_total():
    """Measured total percent, with the test files left out of the count."""
    out = subprocess.run([str(part) for part in total_command()], cwd=str(PACKAGE),
                         capture_output=True, text=True, check=True)
    return int(out.stdout.strip())


def main(argv=None):
    if not GATE.is_file():
        print("world package absent at this commit; nothing to run")
        return 0
    code = _run(test_command(), PACKAGE)
    if code != 0:
        return code
    total = coverage_total()
    print(f"coverage total: {total}")
    return _run([sys.executable, str(GATE), "--total", str(total)], ROOT)


if __name__ == "__main__":
    sys.exit(main())
