"""Tests for state_drift. No network: the Notion side is a fixture."""

import unittest

from state_drift import drift, file_blocks, notion_text

FILE = """# VacuaInterval system state

Shared truth for GitHub, Render and any assistant. If a service disagrees with
this page, this page wins.

- Secrets by name: `GATE_GITHUB_TOKEN`, `GATE_WEBHOOK_SECRET`.
- Mirror in Notion: "VacuaInterval system state", at
  https://app.notion.com/p/example
  It holds this same text. If the two disagree, this page wins.

Details: `ops/hosted-gate/RUNBOOK.md`,
`bridge/CANON-BRIDGE.md`.
"""


def para(text):
    return {"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": text}]}}


def bullet(text):
    return {"type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"plain_text": text}]}}


class FileSide(unittest.TestCase):
    def test_heading_wrap_and_code_marks(self):
        lines = file_blocks(FILE)
        self.assertEqual(len(lines), 3)
        self.assertIn(
            "Shared truth for GitHub, Render and any assistant. If a service disagrees with this page, this page wins.",
            lines,
        )
        self.assertIn("Secrets by name: GATE_GITHUB_TOKEN, GATE_WEBHOOK_SECRET.", lines)
        self.assertIn("Details: ops/hosted-gate/RUNBOOK.md, bridge/CANON-BRIDGE.md.", lines)

    def test_mirror_line_is_skipped(self):
        for line in file_blocks(FILE):
            self.assertNotIn("Mirror in", line)
            self.assertNotIn("app.notion.com", line)


class NotionSide(unittest.TestCase):
    def test_paragraphs_and_bullets_only(self):
        got = notion_text([
            {"type": "heading_1", "heading_1": {"rich_text": [{"plain_text": "Title"}]}},
            para("Hello   there."),
            bullet(""),
            bullet("Mirror in GitHub: ops/SYSTEM-STATE.md on main, at https://x"),
        ])
        self.assertEqual(got, ["Hello there."])

    def test_link_text_is_one_sentence(self):
        got = notion_text([{"type": "paragraph", "paragraph": {"rich_text": [
            {"plain_text": "Mirror in GitHub: at "},
            {"plain_text": "https://example.com"},
            {"plain_text": ". It wins."},
        ]}}])
        self.assertEqual(got, [])


class Drift(unittest.TestCase):
    def test_equal_sides_pass(self):
        lines = file_blocks(FILE)
        self.assertEqual(drift(lines, lines), ([], []))

    def test_one_missing_sentence_fails(self):
        lines = file_blocks(FILE)
        page = lines[:-1]
        missing, extra = drift(lines, page)
        self.assertEqual(missing, [lines[-1]])
        self.assertEqual(extra, [])

    def test_one_extra_sentence_fails(self):
        lines = file_blocks(FILE)
        page = lines + ["A line that only the page has."]
        missing, extra = drift(lines, page)
        self.assertEqual(missing, [])
        self.assertEqual(extra, ["A line that only the page has."])

    def test_order_and_wrapping_do_not_matter(self):
        a = ["One sentence.", "Two sentence."]
        b = ["Two sentence.", "One sentence."]
        self.assertEqual(drift(a, b), ([], []))


if __name__ == "__main__":
    unittest.main()
