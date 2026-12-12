"""Tests for the run record: it must capture inputs, seed and revisions."""
import json
import tempfile
import unittest
from pathlib import Path

from world.provenance import (KERNEL, SCHEMA, ProvenanceError, block_revision,
                              digest, run_record, write_record)


class ProvenanceTests(unittest.TestCase):
    def record(self, **over):
        base = {"inputs": {"brief": "b", "sources": ["s"]}, "outputs": {"tick": 0}, "seed": 42}
        base.update(over)
        return run_record(**base)

    def test_record_shape(self):
        r = self.record()
        self.assertEqual(r["schema"], SCHEMA)
        self.assertEqual(r["seed"], 42)
        self.assertEqual(r["status"], "RECORDED_NOT_APPROVED")
        self.assertEqual(len(r["inputs_sha256"]), 64)
        self.assertEqual(len(r["outputs_sha256"]), 64)

    def test_missing_seed_blocks(self):
        with self.assertRaises(ProvenanceError):
            self.record(seed=None)

    def test_empty_inputs_block(self):
        with self.assertRaises(ProvenanceError):
            self.record(inputs={})

    def test_same_inputs_same_digest_and_new_output_changes_it(self):
        a, b = self.record(), self.record()
        self.assertEqual(a["inputs_sha256"], b["inputs_sha256"])
        self.assertEqual(a["outputs_sha256"], b["outputs_sha256"])
        c = self.record(outputs={"tick": 1}, seed=43)
        self.assertNotEqual(a["outputs_sha256"], c["outputs_sha256"])
        self.assertEqual(c["seed"], 43)

    def test_kernel_revision_is_a_hash_of_the_file(self):
        self.assertTrue(KERNEL.is_file())
        rev = block_revision()
        self.assertEqual(len(rev), 64)
        self.assertEqual(rev, block_revision())

    def test_write_keeps_one_record_per_output(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.record()
            path = write_record(r, d)
            self.assertTrue(path.is_file())
            self.assertEqual(json.loads(path.read_text())["seed"], 42)
            with self.assertRaises(ProvenanceError):
                write_record(r, d)

    def test_foreign_object_refused(self):
        with self.assertRaises(ProvenanceError):
            write_record({"schema": "other"}, tempfile.gettempdir())

    def test_digest_is_stable_across_key_order(self):
        self.assertEqual(digest({"a": 1, "b": 2}), digest({"b": 2, "a": 1}))


if __name__ == "__main__":
    unittest.main()
