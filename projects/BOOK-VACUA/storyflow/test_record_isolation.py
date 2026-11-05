"""Defensive-copy regressions; no approval or concurrency guarantees."""
import copy
import unittest
from test_resolver_safeguards import ResolverFixture, record
from storyflow.ledger import Ledger


class TestRecordIsolation(ResolverFixture):
    def test_nested_anchor_detached_on_ingest(self):
        sar = record("anchor", time_anchor={"thread": "main", "confidence": "high",
                                              "metadata": {"labels": ["original"]}})
        entry = self.ledger.append(sar, "OPEN")
        sar.time_anchor["metadata"]["labels"].append("mutated")
        self.assertEqual(entry["time_anchor"]["metadata"]["labels"], ["original"])

    def test_nested_variant_changes_detached_on_ingest(self):
        sar = self.revision(changes={"time_anchor": {"labels": ["original"]}})
        variant = self.ledger.add_variant(sar, self.base, "test")
        sar.changes["time_anchor"]["labels"].append("mutated")
        self.assertEqual(variant["changes"]["time_anchor"]["labels"], ["original"])

    def test_constructor_detached_from_supplied_data(self):
        source = copy.deepcopy(self.ledger.data)
        detached = Ledger(self.driver, source)
        source["entries"][self.entry_id]["entities"].append("injected")
        source["processed_sars"].add("injected")
        self.assertEqual(detached.get(self.entry_id), self.before)
        self.assertNotIn("injected", detached.data["processed_sars"])

    def test_packet_mutation_cannot_change_ledger(self):
        self.ledger.add_variant(self.revision(), self.base, "test")
        self.ledger.data["unplaced"].append({"entry_id": self.entry_id, "candidates": ["original"]})
        self.ledger.notice("original")
        before = copy.deepcopy(self.ledger.data)
        packet = self.ledger.packet(["Helena"])
        packet["entries"][self.entry_id]["entities"].append("injected")
        packet["variants"]["var-new"]["changes"]["content"] = "injected"
        packet["unplaced"][0]["candidates"].append("injected")
        packet["notices"].append("injected")
        self.assertEqual(self.ledger.data, before)

    def test_variant_lookup_returns_detached_snapshot(self):
        self.ledger.add_variant(self.revision(), self.base, "test")
        variants = self.ledger.variants_for(self.entry_id)
        variants[0]["changes"]["content"] = "injected"
        self.assertEqual(self.ledger.data["variants"]["var-new"]["changes"]["content"], "snow")

    def test_source_mutation_does_not_leak_into_saved_state(self):
        sar = self.revision(changes={"nested": {"values": ["original"]}})
        self.ledger.add_variant(sar, self.base, "test")
        sar.changes["nested"]["values"].append("injected")
        self.ledger.save()
        loaded = Ledger.load(self.driver)
        self.assertEqual(loaded.data["variants"]["var-new"]["changes"]["nested"]["values"],
                         ["original"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
