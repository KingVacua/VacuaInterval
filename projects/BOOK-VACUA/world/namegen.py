"""Naming engine: deterministic, seeded, collision-checked names for everything.

Same (seed, kind, style, index) always gives the same name. Names are OPEN
proposals: the registry refuses reserved canon names, rejects duplicates and
never emits LOCKED. Style banks are declared data, not hidden inference.
Names are NOT checked against real-world businesses or trademarks.
"""
from __future__ import annotations
import hashlib, json, random
from typing import Dict, List

RESERVED = {s.lower() for s in [
    "Vacua", "Helena", "Helena Rennick", "Nephra", "Nephra Ity", "Ity", "Miller",
    "Miller Rennick", "Denise", "Denise Rennick", "Thomas", "Thomas Rennick",
    "Rennick", "Hilt", "VacuaInterval"]}
KINDS = {"person", "building", "item", "town", "business", "faction", "creature", "street"}

STYLES: Dict[str, Dict[str, List[str]]] = {
    "ity_ritual": {"onset": ["Ne", "Ith", "Ox", "Vel", "Ser", "Mor", "Ash", "Kal"],
                   "mid": ["ph", "ra", "th", "sa", "dr", "o", "ul"],
                   "end": ["ra", "is", "um", "ex", "or", "ath"]},
    "working": {"onset": ["Dan", "Mar", "Joe", "Cal", "Ben", "Ray", "Lou", "Walt"],
                "mid": ["", "i", "e"],
                "end": ["ton", "son", "ley", "ford", "man", "s"]},
    "civic": {"onset": ["North", "Cedar", "Iron", "Mill", "Stone", "Harbor", "Elm", "Rail"],
              "mid": [""],
              "end": ["field", "gate", "port", "view", "bridge", "yard", "haven"]},
    "gang": {"onset": ["Rook", "Dusk", "Vex", "Knox", "Brand", "Slate"],
             "mid": ["", "y"],
             "end": ["s", " Row", " Line", " Crew"]},
    "corporate": {"onset": ["Aur", "Zen", "Kor", "Lum", "Vant", "Orbi"],
                  "mid": ["i", "o", "a"],
                  "end": ["tek", "gen", "core", "dyne", "vest"]},
}
KIND_SUFFIX = {
    "building": ["Hall", "Works", "Annex", "Tower", "Depot", "Clinic"],
    "item": ["Pendant", "Ledger", "Key", "Band", "Spike", "Lantern"],
    "business": ["Supply", "Diner", "Haulage", "Pharma", "Security", "Forge"],
    "faction": ["Order", "Syndicate", "Guild", "Bureau", "Circle", "Combine"],
    "creature": ["Moth", "Hound", "Heron", "Crow", "Stag", "Eel"],
    "street": ["Street", "Lane", "Way", "Court", "Row", "Alley"],
    "town": [""], "person": [""],
}

def _rng(seed: str, kind: str, style: str, i: int) -> random.Random:
    h = hashlib.sha256(f"{seed}|{kind}|{style}|{i}".encode()).digest()
    return random.Random(int.from_bytes(h[:8], "big"))

def _stem(r: random.Random, style: str) -> str:
    b = STYLES[style]
    s = r.choice(b["onset"]) + r.choice(b["mid"]) + r.choice(b["end"])
    return s[0].upper() + s[1:]

def propose(seed: str, kind: str, style: str, index: int = 0) -> str:
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind}")
    if style not in STYLES:
        raise ValueError(f"unknown style {style}")
    r = _rng(seed, kind, style, index)
    name = _stem(r, style)
    if kind == "person":
        name = f"{name} {_stem(r, 'working' if style != 'ity_ritual' else style)}"
    suf = r.choice(KIND_SUFFIX[kind])
    return f"{name} {suf}".strip()

class Registry:
    """Allocates unique OPEN names; refuses reserved canon names."""
    def __init__(self, seed: str):
        self.seed, self.entries, self._used = seed, [], set(RESERVED)

    def allocate(self, kind: str, style: str, note: str = "") -> dict:
        for i in range(500):
            n = propose(self.seed, kind, style, len(self.entries) * 1000 + i)
            key = n.lower()
            if key in self._used or any(p in key.split() for p in RESERVED):
                continue
            self._used.add(key)
            e = {"name": n, "kind": kind, "style": style, "status": "OPEN", "note": note}
            self.entries.append(e)
            return e
        raise RuntimeError("name space exhausted for this style")

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.entries, sort_keys=True).encode()).hexdigest()
