"""Ecosystem sandbox: habitats, species, food web, deterministic ticks.

Abstract ticks only. Running it NEVER advances story time, injures a character
or changes canon; outputs are OPEN pressure events for the council to consider.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List

@dataclass
class Species:
    sid: str
    trophic: int            # 0 producer, 1 herbivore/scavenger, 2 predator
    growth: float           # intrinsic growth rate per tick (producers/prey)
    eats: Dict[str, float]  # prey id -> predation efficiency
    death: float = 0.05

@dataclass
class Habitat:
    hid: str
    capacity: float
    pop: Dict[str, float] = field(default_factory=dict)
    pollution: float = 0.0   # 0..1, set by economy

def tick(h: Habitat, species: Dict[str, Species]) -> Dict[str, float]:
    new = {}
    for sid, s in species.items():
        n = h.pop.get(sid, 0.0)
        gain = s.growth * n * (1 - sum(h.pop.get(x, 0.0) for x in species if species[x].trophic == s.trophic) / h.capacity) if s.trophic < 2 else 0.0
        eaten = sum(species[p].eats.get(sid, 0.0) * h.pop.get(sid, 0.0) * h.pop.get(p, 0.0) / h.capacity
                    for p in species if p != sid)
        feed = sum(e * h.pop.get(prey, 0.0) / h.capacity * n for prey, e in s.eats.items())
        loss = s.death * n * (1 + 2 * h.pollution)
        new[sid] = max(0.0, n + gain - eaten + feed - loss)
    h.pop = {k: round(v, 6) for k, v in new.items()}
    return h.pop

def run(h: Habitat, species: Dict[str, Species], ticks: int) -> List[dict]:
    hist = []
    for t in range(ticks):
        hist.append({"t": t, **tick(h, species)})
    return hist

def pressure_events(history: List[dict], floor: float = 0.5) -> List[dict]:
    """OPEN story seeds: collapses and booms found in a simulation run."""
    ev, ids = [], [k for k in history[0] if k != "t"]
    for sid in ids:
        first, last = history[0][sid], history[-1][sid]
        if last < floor:
            ev.append({"kind": "collapse", "species": sid, "status": "OPEN"})
        elif first > 0 and last / first > 3:
            ev.append({"kind": "boom", "species": sid, "status": "OPEN"})
    return ev
