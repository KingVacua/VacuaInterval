"""Tests for the path check: a narrow filter must not hide a test module."""
import unittest

from checks import paths


class PathCheckTests(unittest.TestCase):
    def test_folder_pattern_covers_the_tree(self):
        self.assertTrue(paths.matches("projects/BOOK-VACUA/**", "projects/BOOK-VACUA/world/test_kernel.py"))
        self.assertFalse(paths.matches("projects/BOOK-VACUA/**", "projects/OTHER/test_kernel.py"))

    def test_each_paths_key_is_read(self):
        block = "\n  push:\n    paths:\n      - 'projects/**'\n  pull_request:\n    paths:\n      - 'canon/BRAIN.md'\n"
        self.assertEqual(paths.trigger_paths(block), [["projects/**"], ["canon/BRAIN.md"]])

    def test_paths_ignore_means_always_runs(self):
        self.assertIsNone(paths.trigger_paths("\n  pull_request:\n    paths-ignore:\n      - '**/*.md'\n"))

    def test_current_tree_has_no_problem(self):
        self.assertEqual(paths.problems(), [])


class CommandReaderTests(unittest.TestCase):
    def test_quotes_and_no_quotes(self):
        text = ('unittest discover -s a -p "t.py"\n'
                "unittest discover -s b -p t.py\n"
                "unittest discover -s c -v\n")
        self.assertEqual(paths.discover_runs(text),
                         [("a", "t.py"), ("b", "t.py"), ("c", "test*.py")])

    def test_pytest_targets(self):
        self.assertEqual(paths.pytest_targets("pytest -q tests/test_a.py"), [["tests/test_a.py"]])
        self.assertEqual(paths.pytest_targets("pytest -q -k 'not slow' tests"), [["tests"]])
        self.assertEqual(paths.pytest_targets("python -m pytest -q"), [["."]])

    def test_unread_command_is_reported(self):
        self.assertEqual(paths.unread("run: python -m unittest my.module\n"),
                         ["run: python -m unittest my.module"])


if __name__ == "__main__":
    unittest.main()
