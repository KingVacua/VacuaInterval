"""Tests for the fault check: each rule must fire on its own pattern."""
import unittest

from checks import faults

PINNED = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"


class FaultTests(unittest.TestCase):
    def test_clean_workflow_passes(self):
        text = f"on:\n  push:\npermissions:\n  contents: read\n      - uses: {PINNED}\n      - run: echo ok\n"
        self.assertEqual(faults.faults("a.yml", text), [])

    def test_fork_target_is_reported(self):
        self.assertTrue(faults.faults("a.yml", "on:\n  pull_request_target:\n"))

    def test_unpinned_action_is_reported(self):
        self.assertEqual(len(faults.faults("a.yml", "      - uses: actions/checkout@v4\n")), 1)

    def test_local_action_is_allowed(self):
        self.assertEqual(faults.faults("a.yml", "      - uses: ./x.yml\n"), [])

    def test_expression_in_run_line_is_reported(self):
        self.assertEqual(len(faults.faults("a.yml", "        run: echo ${{ github.sha }}\n")), 1)

    def test_push_outside_the_writer_is_reported(self):
        self.assertEqual(len(faults.faults("a.yml", "run: git push origin HEAD\n")), 1)
        self.assertEqual(faults.faults("book-vacua-approved-repair.yml", "run: git push\n"), [])

    def test_contents_write_outside_the_writer_is_reported(self):
        text = "permissions:\n  contents: write\n"
        self.assertEqual(len(faults.faults("a.yml", text)), 1)
        self.assertEqual(faults.faults("book-vacua-approved-repair.yml", text), [])

    def test_write_all_is_reported(self):
        self.assertEqual(len(faults.faults("a.yml", "permissions: write-all\n")), 1)

    def test_current_tree_has_no_fault(self):
        self.assertEqual(faults.problems(), [])


if __name__ == "__main__":
    unittest.main()
