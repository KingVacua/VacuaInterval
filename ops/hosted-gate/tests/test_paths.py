"""Tests for the path check: a narrow filter must not hide a test module."""
import unittest

from checks import paths


class PathCheckTests(unittest.TestCase):
    def test_folder_pattern_covers_the_tree(self):
        self.assertTrue(paths.matches("projects/BOOK-VACUA/**", "projects/BOOK-VACUA/world/test_kernel.py"))
        self.assertTrue(paths.matches("projects/BOOK-VACUA/**", "projects/BOOK-VACUA"))
        self.assertFalse(paths.matches("projects/BOOK-VACUA/**", "projects/OTHER/test_kernel.py"))

    def test_file_pattern_is_exact(self):
        self.assertTrue(paths.matches("canon/BRAIN.md", "canon/BRAIN.md"))
        self.assertFalse(paths.matches("canon/BRAIN.md", "canon/BRAIN.md.bak"))

    def test_star_stays_inside_one_folder(self):
        self.assertTrue(paths.matches(".github/workflows/*.yml", ".github/workflows/a.yml"))
        self.assertFalse(paths.matches(".github/workflows/*.yml", ".github/sub/a.yml"))

    def test_merge_pattern_covers_all(self):
        self.assertTrue(paths.matches("**", "anything/at/all.py"))

    def test_paths_ignore_means_always_runs(self):
        block = "\n  push:\n    paths-ignore:\n      - '**/*.md'\n"
        self.assertIsNone(paths.trigger_paths(block))

    def test_no_filter_means_always_runs(self):
        self.assertIsNone(paths.trigger_paths("\n  push:\n    branches: [main]\n"))

    def test_each_paths_key_is_read(self):
        block = "\n  push:\n    paths:\n      - 'projects/**'\n  pull_request:\n    paths:\n      - 'canon/BRAIN.md'\n"
        lists = paths.trigger_paths(block)
        self.assertEqual(lists, [["projects/**"], ["canon/BRAIN.md"]])

    def test_current_tree_has_no_problem(self):
        self.assertEqual(paths.problems(), [])


if __name__ == "__main__":
    unittest.main()
