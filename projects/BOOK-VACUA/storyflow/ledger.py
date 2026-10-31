"""Storyflow kernel, part 2: the ledger.

The ledger is the shared story record. Sessions never write it; only the
integrator does, and only through an atomic save after a fully successful
processing run. A failed run leaves the ledger file untouched, so the ledger
revision never advances on top of a failure.

Entry statuses:
  OPEN        proposed, awaiting checkpoint approval
  CANON       user-approved and integrated
  LOCKED      frozen; protected from all automatic edits
  RETIRED     withdrawn from use, history preserved
  SUPERSEDED  replaced by a newer version, kept for provenance
"""
from __future__ import annotations

import difflib
import json
import os
from typing import Any, Dict, List, Optional

from .sar import SAR, SALError

LEDGER_PATH = os.path.join("storyflow", "ledger", "ledger.json")
FOLD_SIMILARITY = 0.82  # same entities + kind above this ratio reads as the same beat

STATUSES = ("OPEN", "CANON", "LOCKED", "RETIRED", "SUPERSEDED")


class Ledger:
    """In-memory view of the ledger file with atomic persistence."""

    def __init__(self, driver, data: Optional[Dict[str, Any]] = None):
        self.driver = driver
        self.data = data or _empty_ledger()

    # -- lifecycle -----------------------------------------------------------
    @classmethod
    def load(cls, driver) -> "Ledger":
        if driver.exists(LEDGER_PATH):
            data = json.loads(driver.read(LEDGER_PATH))
            data["processed_sars"] = set(data.get("processed_sars", []))
            return cls(driver, data)
        return cls(driver)

    def save(self) -> None:
        """Atomic write; readers never observe a torn ledger."""
        data = dict(self.data)
        data["processed_sars"] = sorted(self.data["processed_sars"])
        self.driver.write_atomic(LEDGER_PATH, json.dumps(data, indent=2))

    @property
    def rev(self) -> int:
        return int(self.data["rev"])

    def advance_rev(self) -> int:
        self.data["rev"] = self.rev + 1
        return self.rev

    # -- lookups --------------------------------------------------------------
    def entries(self) -> Dict[str, Dict[str, Any]]:
        return self.data["entries"]

    def get(self, entry_id: str) -> Optional[Dict[str, Any]]:
        return self.entries().get(entry_id)

    def find_by_hash(self, content_hash: str) -> Optional[Dict[str, Any]]:
        for entry in self.entries().values():
            if entry["content_hash"] == content_hash:
                return entry
        return None

    def find_similar(self, sar: SAR) -> Optional[Dict[str, Any]]:
        """Same entities + kind with near-identical normalized content."""
        for entry in self.entries().values():
            if set(entry["entities"]) & set(sar.entities) and entry["kind"] == sar.kind:
                ratio = difflib.SequenceMatcher(
                    None, entry["content"].lower(), sar.content.lower()
                ).quick_ratio()
                if ratio >= FOLD_SIMILARITY:
                    return entry
        return None

    def variants_for(self, entry_id: str) -> List[Dict[str, Any]]:
        return [v for v in self.data["variants"].values() if v["base"] == entry_id]

    # -- writes (integrator only) ---------------------------------------------
    def _new_entry(self, sar: SAR, status: str) -> Dict[str, Any]:
        entry_id = f"bov-{sar.sar_id}"
        entry = {
            "entry_id": entry_id,
            "kind": sar.kind,
            "entities": list(sar.entities),
            "content": sar.content,
            "time_anchor": sar.time_anchor,
            "status": status,
            "provenance": [sar.sar_id],
            "details": [],
            "links": [],
            "supersedes": sar.supersedes,
            "superseded_by": None,
            "content_hash": sar.content_hash,
        }
        self.entries()[entry_id] = entry
        return entry

    def append(self, sar: SAR, status: str = "CANON") -> Dict[str, Any]:
        entry = self._new_entry(sar, status)
        self.data["processed_sars"].add(sar.sar_id)
        return entry

    def dedupe(self, sar: SAR) -> Dict[str, Any]:
        entry = self.find_by_hash(sar.content_hash)
        assert entry is not None
        entry["provenance"].append(sar.sar_id)
        self.data["processed_sars"].add(sar.sar_id)
        return entry

    def fold(self, sar: SAR, target: Dict[str, Any]) -> Dict[str, Any]:
        """Attach as a detail; keep the target's text unchanged."""
        target["details"].append(
            {"sar_id": sar.sar_id, "content": sar.content,
             "origin": sar.origin, "approved": sar.user_approved}
        )
        target["provenance"].append(sar.sar_id)
        self.data["processed_sars"].add(sar.sar_id)
        return target

    def echo(self, sar: SAR, original: Dict[str, Any], status: str = "CANON") -> Dict[str, Any]:
        """Keep the reusable beat and cross-link both directions."""
        entry = self._new_entry(sar, status)
        entry["links"].append(original["entry_id"])
        original["links"].append(entry["entry_id"])
        self.data["processed_sars"].add(sar.sar_id)
        return entry

    def unplace(self, sar: SAR) -> Dict[str, Any]:
        entry = self._new_entry(sar, "CANON" if sar.user_approved else "OPEN")
        entry["time_anchor"] = None
        record = {
            "entry_id": entry["entry_id"],
            "candidates": _placement_candidates(sar, self),
            "reason": "missing or ambiguous time_anchor",
        }
        self.data["unplaced"].append(record)
        self.data["processed_sars"].add(sar.sar_id)
        return entry

    def fast_forward(self, sar: SAR) -> Dict[str, Any]:
        """Replace a superseded entry; the old one is retained, linked back."""
        old = self.get(sar.supersedes)
        assert old is not None
        old["status"] = "SUPERSEDED"
        old["superseded_by"] = f"bov-{sar.sar_id}"
        entry = self._new_entry(sar, "CANON")
        old_provenance = list(old["provenance"])
        entry["provenance"] = old_provenance + [sar.sar_id]
        self.data["processed_sars"].add(sar.sar_id)
        return entry

    def add_variant(self, sar: SAR, base: Dict[str, Any], reason: str) -> Dict[str, Any]:
        """Parallel version. Canon is never overwritten."""
        variant_id = f"var-{sar.sar_id}"
        variant = {
            "variant_id": variant_id,
            "base": base["entry_id"],
            "reason": reason,
            "content": sar.content,
            "changes": sar.changes,
            "entities": list(sar.entities),
            "provenance": [sar.sar_id],
            "approved": sar.user_approved,
        }
        self.data["variants"][variant_id] = variant
        self.data["processed_sars"].add(sar.sar_id)
        return variant

    def notice(self, text: str) -> None:
        self.data["notices"].append(text)

    def sar_processed(self, sar_id: str) -> bool:
        return sar_id in self.data["processed_sars"]

    def packet(self, entities: List[str]) -> Dict[str, Any]:
        """Pull packet: only entries and variants touching the given entities."""
        wanted = set(entities)
        entries = {
            eid: e for eid, e in self.entries().items()
            if wanted & set(e["entities"])
        }
        entry_ids = set(entries)
        variants = {
            vid: v for vid, v in self.data["variants"].items()
            if v["base"] in entry_ids or wanted & set(v["entities"])
        }
        unplaced = [u for u in self.data["unplaced"]
                    if u["entry_id"] in entry_ids]
        return {
            "rev": self.rev,
            "entries": entries,
            "variants": variants,
            "unplaced": unplaced,
            "notices": list(self.data["notices"]),
        }


def _empty_ledger() -> Dict[str, Any]:
    return {
        "rev": 0,
        "entries": {},
        "variants": {},
        "unplaced": [],
        "notices": [],
        "processed_sars": set(),
    }


def _placement_candidates(sar: SAR, ledger: "Ledger") -> List[str]:
    """Ranked guesses for where an unplaced beat belongs. Suggestions only."""
    hits = []
    for entry in ledger.entries().values():
        if set(entry["entities"]) & set(sar.entities) and entry["kind"] == sar.kind:
            hits.append(entry["entry_id"])
    return hits[:3]
