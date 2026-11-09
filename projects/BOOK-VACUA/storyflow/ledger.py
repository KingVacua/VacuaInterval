"""Storyflow ledger: detached input plus bounded write guards.

Approval flags are validated but not authenticated. Internal data and lookup
handles remain mutable for resolver compatibility. No concurrency lock or
trusted approval service is implemented here. Revisions stay variants.
"""
from __future__ import annotations

from copy import deepcopy
import difflib
import json
import os
from typing import Any, Dict, List, Optional
from .sar import SAR, SALError

LEDGER_PATH = os.path.join("storyflow", "ledger", "ledger.json")
FOLD_SIMILARITY = 0.82
STATUSES = ("OPEN", "CANON", "LOCKED", "RETIRED", "SUPERSEDED")
PROTECTED = frozenset({"LOCKED", "RETIRED", "SUPERSEDED"})


class Ledger:
    def __init__(self, driver, data: Optional[Dict[str, Any]] = None):
        self.driver = driver
        self.data = deepcopy(data) if data else _empty_ledger()

    @classmethod
    def load(cls, driver) -> "Ledger":
        if driver.exists(LEDGER_PATH):
            data = json.loads(driver.read(LEDGER_PATH))
            data["processed_sars"] = set(data.get("processed_sars", []))
            return cls(driver, data)
        return cls(driver)

    def save(self) -> None:
        data = deepcopy(self.data)
        data["processed_sars"] = sorted(data["processed_sars"])
        self.driver.write_atomic(LEDGER_PATH, json.dumps(data, indent=2))

    @property
    def rev(self) -> int:
        return int(self.data["rev"])

    def advance_rev(self) -> int:
        self.data["rev"] = self.rev + 1
        return self.rev

    def entries(self) -> Dict[str, Dict[str, Any]]:
        return self.data["entries"]

    def get(self, entry_id: str) -> Optional[Dict[str, Any]]:
        return self.entries().get(entry_id)

    def _guard_record(self, sar: SAR) -> None:
        sar.validate()
        if type(sar.user_approved) is not bool:
            raise SALError("approval must be a boolean")
        if sar.user_approved and sar.origin != "user":
            raise SALError("assistant proposals cannot grant approval")

    def _guard_new(self, sar: SAR, status: str) -> None:
        self._guard_record(sar)
        if status not in ("OPEN", "CANON"):
            raise SALError("automatic entry status denied")
        if sar.kind == "revision":
            raise SALError("revision promotion disabled; preserve a variant")
        if status == "CANON" and sar.user_approved is not True:
            raise SALError("unapproved entry cannot become CANON")
        if f"bov-{sar.sar_id}" in self.entries() or sar.sar_id in self.data["processed_sars"]:
            raise SALError("record identity already applied")

    def _guard_target(self, sar: SAR, target: Dict[str, Any]) -> None:
        self._guard_record(sar)
        if type(target) is not dict or self.get(target.get("entry_id")) is not target:
            raise SALError("target must be the actual ledger entry")
        status = target.get("status")
        if status in PROTECTED or status not in ("OPEN", "CANON"):
            raise SALError("protected or invalid target status")
        if sar.kind == "revision":
            raise SALError("revision mutation disabled; preserve a variant")
        if status == "CANON" and sar.user_approved is not True:
            raise SALError("unapproved input cannot mutate CANON")

    def find_by_hash(self, content_hash: str) -> Optional[Dict[str, Any]]:
        for entry in self.entries().values():
            if entry["content_hash"] == content_hash:
                return entry
        return None

    def find_similar(self, sar: SAR) -> Optional[Dict[str, Any]]:
        for entry in self.entries().values():
            if set(entry["entities"]) & set(sar.entities) and entry["kind"] == sar.kind:
                ratio = difflib.SequenceMatcher(None, entry["content"].lower(), sar.content.lower()).quick_ratio()
                if ratio >= FOLD_SIMILARITY:
                    return entry
        return None

    def variants_for(self, entry_id: str) -> List[Dict[str, Any]]:
        return deepcopy([v for v in self.data["variants"].values() if v["base"] == entry_id])

    def _new_entry(self, sar: SAR, status: str) -> Dict[str, Any]:
        self._guard_new(sar, status)
        entry_id = f"bov-{sar.sar_id}"
        entry = {
            "entry_id": entry_id, "kind": sar.kind,
            "entities": deepcopy(sar.entities), "content": sar.content,
            "time_anchor": deepcopy(sar.time_anchor), "status": status,
            "provenance": [sar.sar_id], "details": [], "links": [],
            "supersedes": sar.supersedes, "superseded_by": None,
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
        self._guard_target(sar, entry)
        entry["provenance"].append(sar.sar_id)
        self.data["processed_sars"].add(sar.sar_id)
        return entry

    def fold(self, sar: SAR, target: Dict[str, Any]) -> Dict[str, Any]:
        self._guard_target(sar, target)
        target["details"].append({"sar_id": sar.sar_id, "content": sar.content,
                                   "origin": sar.origin, "approved": sar.user_approved})
        target["provenance"].append(sar.sar_id)
        self.data["processed_sars"].add(sar.sar_id)
        return target

    def echo(self, sar: SAR, original: Dict[str, Any], status: str = "CANON") -> Dict[str, Any]:
        self._guard_target(sar, original)
        entry = self._new_entry(sar, status)
        entry["links"].append(original["entry_id"])
        original["links"].append(entry["entry_id"])
        self.data["processed_sars"].add(sar.sar_id)
        return entry

    def unplace(self, sar: SAR) -> Dict[str, Any]:
        entry = self._new_entry(sar, "CANON" if sar.user_approved else "OPEN")
        entry["time_anchor"] = None
        self.data["unplaced"].append({"entry_id": entry["entry_id"],
                                      "candidates": _placement_candidates(sar, self),
                                      "reason": "missing or ambiguous time_anchor"})
        self.data["processed_sars"].add(sar.sar_id)
        return entry

    def fast_forward(self, sar: SAR) -> Dict[str, Any]:
        raise SALError("automatic revision promotion disabled; preserve a variant")

    def add_variant(self, sar: SAR, base: Dict[str, Any], reason: str) -> Dict[str, Any]:
        self._guard_record(sar)
        variant_id = f"var-{sar.sar_id}"
        if variant_id in self.data["variants"] or sar.sar_id in self.data["processed_sars"]:
            raise SALError("record identity already applied")
        variant = {
            "variant_id": variant_id, "base": base["entry_id"], "reason": reason,
            "content": sar.content, "changes": deepcopy(sar.changes),
            "entities": deepcopy(sar.entities), "provenance": [sar.sar_id],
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
        wanted = set(entities)
        entries = {eid: e for eid, e in self.entries().items() if wanted & set(e["entities"])}
        entry_ids = set(entries)
        variants = {vid: v for vid, v in self.data["variants"].items()
                    if v["base"] in entry_ids or wanted & set(v["entities"])}
        unplaced = [u for u in self.data["unplaced"] if u["entry_id"] in entry_ids]
        return deepcopy({"rev": self.rev, "entries": entries, "variants": variants,
                         "unplaced": unplaced, "notices": self.data["notices"]})


def _empty_ledger() -> Dict[str, Any]:
    return {"rev": 0, "entries": {}, "variants": {}, "unplaced": [],
            "notices": [], "processed_sars": set()}


def _placement_candidates(sar: SAR, ledger: "Ledger") -> List[str]:
    hits = []
    for entry in ledger.entries().values():
        if set(entry["entities"]) & set(sar.entities) and entry["kind"] == sar.kind:
            hits.append(entry["entry_id"])
    return hits[:3]
