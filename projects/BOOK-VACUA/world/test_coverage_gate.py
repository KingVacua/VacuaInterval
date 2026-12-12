"""Tests for the coverage floor gate: the gate must fail when the total falls."""
import json
import tempfile
import unittest
from pathlib import Path

import world.coverage_gate as gate


class CoverageGateTests(unittest.TestCase):
    def floor_file(self, data):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / 'floor.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        return str(path)

    def run_gate(self, total, data):
        return gate.main(['--total', str(total), '--floor', self.floor_file(data)])

    def test_total_at_the_floor_passes(self):
        self.assertEqual(self.run_gate(90, {'total': 90}), 0)

    def test_total_above_the_floor_passes(self):
        self.assertEqual(self.run_gate(95, {'total': 90}), 0)

    def test_total_below_the_floor_fails(self):
        self.assertEqual(self.run_gate(89, {'total': 90}), 1)

    def test_unreadable_total_fails(self):
        self.assertEqual(self.run_gate('nope', {'total': 90}), 1)

    def test_bad_floor_file_fails(self):
        self.assertEqual(self.run_gate(90, {'floor': 90}), 1)
        self.assertEqual(self.run_gate(90, {'total': 101}), 1)


if __name__ == '__main__':
    unittest.main()
