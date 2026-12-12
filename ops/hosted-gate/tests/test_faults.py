"""Tests for the writer check: the two rules no other check makes."""
import unittest

from checks import faults


class FaultTests(unittest.TestCase):
    def test_read_only_workflow_passes(self):
        text = "permissions:\n  contents: read\n  issues: write\nrun: echo ok\n"
        self.assertEqual(faults.faults("a.yml", text), [])

    def test_contents_write_outside_the_writer_is_reported(self):
        text = "permissions:\n  contents: write\n"
        self.assertEqual(len(faults.faults("a.yml", text)), 1)
        self.assertEqual(faults.faults("book-vacua-approved-repair.yml", text), [])

    def test_push_outside_the_writer_is_reported(self):
        self.assertEqual(len(faults.faults("a.yml", "run: git push origin HEAD\n")), 1)
        self.assertEqual(faults.faults("book-vacua-approved-repair.yml", "run: git push\n"), [])

    def test_rules_owned_by_other_checks_are_not_repeated(self):
        text = ("on:\n  pull_request_target:\npermissions:\n  issues: write\n"
                "permissions: write-all\n- uses: actions/checkout@v4\n"
                "run: echo ${{ github.sha }}\n")
        self.assertEqual(faults.faults("a.yml", text), [])

    def test_current_tree_has_no_fault(self):
        self.assertEqual(faults.problems(), [])


if __name__ == "__main__":
    unittest.main()
