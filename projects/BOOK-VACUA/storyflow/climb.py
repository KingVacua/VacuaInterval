"""BOOK-VACUA climb engine: lexical ascent from word usage to triggered responses.

Specific word usages are scored, and the scores drive mathematically computed
narrative climbs. Motif language recurring across scenes builds persistence;
persistence crossing ladder rungs fires triggered responses; hysteresis gives
cooldowns so a motif can rest and re-escalate later.

The math, per word family (e.g. a motif like "cold", "blood", "light"):

  scene score    S_F = (sum of term weights used) / sqrt(scene word count)
                  -- length-damped, so long scenes do not drown short ones
  persistence    R_F <- lambda * R_F + S_F        (exponential moving average)
                  -- recurrence compounds; absence decays it
  ladder rungs   T_k = base * growth^k           (geometric escalation ladder)
  climb          R_F crossing rung k upward fires a CLIMB event to level k
  release        R_F < rung(level) * hysteresis steps down one rung (cooldown)
  payoff         family present in >= min_scenes AND level >= 3, once

Responses are advisory pacing signals attached to the story, never canon:
  level 1  echo          permit a subtle callback to the motif
  level 2  foreground    place the motif where the reader's eye lands
  level 3  manifestation let the motif act on the scene (narrative spike)
  level 4  climax-ready  schedule a payoff scene (requires Vacua's approval)

Word families are configuration, not canon: the shipped defaults are neutral
seeds meant to be replaced by canon-derived lexicons.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

WORD_RE = re.compile(r"[a-z']+")
MAX_LEVEL = 4

RESPONSES = {
    1: "echo: permit a subtle callback to the motif",
    2: "foreground: place the motif where the reader's eye lands",
    3: "manifestation: let the motif act on the scene (narrative spike)",
    4: "climax-ready: schedule a payoff scene (requires Vacua's approval)",
}


@dataclass
class Family:
    name: str
    terms: Dict[str, float]          # word -> weight
    base: float = 1.0                # first ladder rung
    growth: float = 2.0              # rung multiplier
    persistence: float = 0.6         # decay per scene (EMA lambda)
    hysteresis: float = 0.5          # release threshold fraction
    min_scenes: int = 3              # scenes before payoff can be ready

    def rung(self, level: int) -> float:
        return self.base * (self.growth ** level)


@dataclass
class ClimbEvent:
    family: str
    entry_id: str
    kind: str          # CLIMB | RELEASE | PAYOFF_READY
    from_level: int
    to_level: int
    response: str

    def to_dict(self) -> Dict:
        return self.__dict__.copy()


class ClimbTracker:
    def __init__(self, families: List[Family]):
        if not families:
            raise ValueError("at least one word family is required")
        self.families: Dict[str, Family] = {f.name: f for f in families}
        self.state: Dict[str, Dict] = {
            f.name: {"persistence": 0.0, "level": 0, "scenes": 0, "payoff": False}
            for f in families
        }

    # -- scoring ---------------------------------------------------------------
    @staticmethod
    def tokenize(text: str) -> List[str]:
        return WORD_RE.findall(text.lower())

    def score(self, text: str) -> Dict[str, float]:
        """Weighted term usage per family, damped by scene length."""
        words = self.tokenize(text)
        scores = {name: 0.0 for name in self.families}
        if not words:
            return scores
        norm = math.sqrt(len(words))
        for name, fam in self.families.items():
            hits = 0.0
            for w in words:
                weight = (fam.terms.get(w)
                          or fam.terms.get(w.rstrip("s"))
                          or fam.terms.get(w.rstrip("es")))
                if weight:
                    hits += weight
            scores[name] = hits / norm
        return scores

    # -- the climb -------------------------------------------------------------
    def update(self, entry_id: str, text: str) -> List[ClimbEvent]:
        """Advance every family over one scene; return the fired events."""
        events: List[ClimbEvent] = []
        scores = self.score(text)
        for name, fam in self.families.items():
            st = self.state[name]
            st["persistence"] = fam.persistence * st["persistence"] + scores[name]

            target = 0
            while target < MAX_LEVEL and st["persistence"] >= fam.rung(target + 1):
                target += 1
            if target < st["level"]:
                # hold zone: above rung(level)*hysteresis the level holds;
                # below it, cool down one rung at a time
                if st["persistence"] < fam.rung(st["level"]) * fam.hysteresis:
                    target = st["level"] - 1
                else:
                    target = st["level"]

            if target > st["level"]:
                for lv in range(st["level"] + 1, target + 1):
                    events.append(ClimbEvent(name, entry_id, "CLIMB",
                                             lv - 1, lv, RESPONSES[lv]))
                st["level"] = target
            elif target < st["level"]:
                events.append(ClimbEvent(
                    name, entry_id, "RELEASE", st["level"], target,
                    "cooldown: let the motif rest; it may re-escalate later"))
                st["level"] = target

            if scores[name] > 0:
                st["scenes"] += 1
            if (not st["payoff"] and st["scenes"] >= fam.min_scenes
                    and st["level"] >= 3):
                st["payoff"] = True
                events.append(ClimbEvent(name, entry_id, "PAYOFF_READY",
                                         st["level"], st["level"], RESPONSES[4]))
        return events

    def status(self) -> Dict[str, Dict]:
        return {name: dict(s) for name, s in self.state.items()}


def analyze_ledger(ledger, tracker: ClimbTracker) -> Dict:
    """Run the climb over integrated ledger entries, in entry-time order.

    Entry ids embed the SAR timestamp (bov-<ms>-<rand>), so sorting by id
    replays the ledger in the order the story material arrived.
    """
    entries = sorted(ledger.entries().values(), key=lambda e: e["entry_id"])
    events: List[ClimbEvent] = []
    for entry in entries:
        events.extend(tracker.update(entry["entry_id"], entry["content"]))
    return {
        "scenes": len(entries),
        "events": [e.to_dict() for e in events],
        "status": tracker.status(),
    }


def seed_families() -> List[Family]:
    """Neutral starter lexicons. Replace with canon-derived families."""
    return [
        Family("cold", {"cold": 1.0, "frost": 1.0, "ice": 1.0, "snow": 1.0,
                       "shiver": 1.5, "winter": 1.0}),
        Family("blood", {"blood": 1.5, "bleed": 1.0, "wound": 1.0,
                         "scar": 1.0, "bruise": 1.0}),
        Family("light", {"light": 1.0, "candle": 1.0, "glow": 1.0,
                         "ember": 1.2, "flame": 1.2}),
        Family("tension", {"silence": 1.0, "stare": 1.0, "grip": 1.0,
                           "breath": 1.0, "still": 1.0}),
    ]


def load_families(path: str) -> List[Family]:
    """Families from JSON: [{"name": ..., "terms": {word: weight}, ...}]"""
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return [Family(**item) for item in raw]
