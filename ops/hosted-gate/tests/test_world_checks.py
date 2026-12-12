"""Tests for the world check the free gate runs.

They check the wiring, not the world suite: the gate must find the repository
and must stay quiet on a commit that predates the world package.
"""
import tempfile
import unittest
from pathlib import Path

from checks import world


class WorldChecksTests(unittest.TestCase):
    def test_root_is_the_repository(self):
        # the world package may be absent on an old commit; the gate root is not
        self.assertTrue((world.ROOT / "ops" / "hosted-gate").is_dir())

    def test_commands_name_the_floor_and_the_tests(self):
        tests = " ".join(world.test_command())
        self.assertIn("coverage", tests)
        self.assertIn("test_*.py", tests)
        self.assertIn("--format=total", " ".join(world.total_command()))

    def test_absent_package_is_skipped(self):
        old = world.GATE
        world.GATE = Path(tempfile.gettempdir()) / "no-such-coverage_gate.py"
        try:
            self.assertEqual(world.main([]), 0)
        finally:
            world.GATE = old


if __name__ == "__main__":
    unittest.main()
