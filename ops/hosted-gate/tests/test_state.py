"""Tests for the state check: the page and the runbook must match the gate."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from checks import state

GATE = """
services:
  - key: GATE_COMMANDS
    value: >-
      [["python", "-m", "compileall", "-q", "."],
      {"cmd": ["python", "ops/hosted-gate/checks/state.py"], "requires": "ops/SYSTEM-STATE.md"}]
      - key: GATE_WEBHOOK_SECRET
"""

PAGE = (
    "The gate runs two gate commands.\n"
    "A short commit reads `[gate-v2] 1 command(s) passed, 1 skipped`.\n"
)

RUNBOOK = (
    "Run the checks by hand:\n\n"
    "    python ops/hosted-gate/checks/state.py\n\n"
    "A full pass reads `[gate-v2] 2 command(s) passed`.\n"
    "A short commit reads `[gate-v2] 1 command(s) passed, 1 skipped`.\n"
)


def problems(gate=GATE, page=PAGE, runbook=RUNBOOK):
    """Run the check against the three texts, with no file edited by hand."""
    with tempfile.TemporaryDirectory() as tmp:
        paths = {}
        for name, text in (("gate", gate), ("page", page), ("runbook", runbook)):
            path = Path(tmp) / name
            path.write_text(text, encoding="utf-8")
            paths[name] = path
        with mock.patch.object(state, "GATE", paths["gate"]), \
                mock.patch.object(state, "PAGE", paths["page"]), \
                mock.patch.object(state, "RUNBOOK", paths["runbook"]):
            return state.problems()


class StateCheckTests(unittest.TestCase):
    def test_a_matching_page_and_runbook_pass(self):
        self.assertEqual(problems(), [])

    def test_page_count_that_differs_from_the_gate_fails(self):
        page = PAGE.replace("two gate commands", "three gate commands")
        self.assertEqual(
            problems(page=page),
            ["ops/SYSTEM-STATE.md says 3 gate commands; render.yaml has 2"],
        )

    def test_page_example_that_does_not_add_up_fails(self):
        page = PAGE.replace("1 command(s) passed, 1 skipped", "1 command(s) passed, 0 skipped")
        self.assertEqual(
            problems(page=page),
            ["ops/SYSTEM-STATE.md example adds up to 1; render.yaml has 2"],
        )

    def test_runbook_count_that_differs_from_the_gate_fails(self):
        runbook = RUNBOOK.replace("2 command(s) passed`", "3 command(s) passed`")
        self.assertEqual(
            problems(runbook=runbook),
            ["ops/hosted-gate/RUNBOOK.md says 3 command(s) passed; render.yaml has 2"],
        )

    def test_runbook_skip_example_that_does_not_add_up_fails(self):
        runbook = RUNBOOK.replace("1 command(s) passed, 1 skipped", "1 command(s) passed, 0 skipped")
        self.assertEqual(
            problems(runbook=runbook),
            ["ops/hosted-gate/RUNBOOK.md skip example adds up to 1; render.yaml has 2"],
        )

    def test_runbook_hand_run_list_that_leaves_a_check_out_fails(self):
        runbook = RUNBOOK.replace("    python ops/hosted-gate/checks/state.py\n", "")
        self.assertEqual(
            problems(runbook=runbook),
            ["ops/hosted-gate/RUNBOOK.md hand-run list is missing ops/hosted-gate/checks/state.py"],
        )


class MissingLineTests(unittest.TestCase):
    """A file that drops a line must fail, not pass by silence."""

    def test_page_without_a_count_fails(self):
        page = "The gate has some commands.\n1 command(s) passed, 1 skipped\n"
        self.assertEqual(
            problems(page=page),
            ["ops/SYSTEM-STATE.md: no '<number> gate commands' claim"],
        )

    def test_page_without_an_example_fails(self):
        self.assertEqual(
            problems(page="The gate runs two gate commands.\n"),
            ["ops/SYSTEM-STATE.md: no 'N command(s) passed, M skipped' example"],
        )

    def test_runbook_without_a_status_line_fails(self):
        runbook = "    python ops/hosted-gate/checks/state.py\n"
        self.assertEqual(
            problems(runbook=runbook),
            [
                "ops/hosted-gate/RUNBOOK.md: no '[gate-v2] N command(s) passed' line",
                "ops/hosted-gate/RUNBOOK.md: no '[gate-v2] N command(s) passed, M skipped' line",
            ],
        )

    def test_runbook_without_the_skip_example_fails(self):
        runbook = RUNBOOK.replace(
            "A short commit reads `[gate-v2] 1 command(s) passed, 1 skipped`.\n", ""
        )
        self.assertEqual(
            problems(runbook=runbook),
            ["ops/hosted-gate/RUNBOOK.md: no '[gate-v2] N command(s) passed, M skipped' line"],
        )


class CurrentTreeTests(unittest.TestCase):
    def test_current_tree_has_no_problem(self):
        self.assertEqual(state.problems(), [])


if __name__ == "__main__":
    unittest.main()
