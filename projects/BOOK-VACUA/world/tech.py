"""Technology scarcity: ancient relics stay rare, new high-tech stays scarce.

Every artifact must be bound to specific incidents (past or future) and carries a
hard copy cap. Ancient relics are never market goods. Emerging high-tech spreads
slowly and is capped to a small share of the population. All entries are OPEN
proposals; this module cannot LOCK canon or place anything in the streets.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List

ERAS = {"ancient", "emerging", "common"}
MAX_ANCIENT_COPIES = 3          # per artifact kind, whole world
EMERGING_ADOPTION_CAP = 0.02    # at most 2% of a population
MARKET_ERAS = {"emerging", "common"}

@dataclass
class Incident:
    iid: str
    when: str               # "past" or "future" (relative to the open story)
    summary: str
    status: str = "OPEN"

@dataclass
class Tech:
    tid: str
    era: str
    copies: int
    roles: List[str]        # incident ids this tech plays a specific part in
    holders: List[str] = field(default_factory=list)
    status: str = "OPEN"

def validate(t: Tech, incidents: Dict[str, Incident]) -> None:
    if t.era not in ERAS: raise ValueError(f"{t.tid}: unknown era {t.era}")
    if t.status in {"LOCKED", "RETIRED"}: raise ValueError("tech cannot self-lock")
    if t.era != "common" and not t.roles:
        raise ValueError(f"{t.tid}: rare tech needs at least one specific incident role")
    for r in t.roles:
        if r not in incidents: raise ValueError(f"{t.tid}: unknown incident {r}")
        if incidents[r].when not in {"past", "future"}: raise ValueError(f"bad timing on {r}")
    if t.era == "ancient" and not 1 <= t.copies <= MAX_ANCIENT_COPIES:
        raise ValueError(f"{t.tid}: ancient relics are capped at {MAX_ANCIENT_COPIES} copies")
    if t.era == "ancient" and len(t.holders) > t.copies:
        raise ValueError(f"{t.tid}: more holders than copies")

def market_listable(t: Tech) -> bool:
    return t.era in MARKET_ERAS and not (t.era == "emerging" and t.copies <= 0)

def adoption_curve(population: int, ticks: int, rate: float = 0.25, seed_users: int = 1) -> List[int]:
    """Slow logistic spread, hard-capped at EMERGING_ADOPTION_CAP of population."""
    cap = max(1, int(population * EMERGING_ADOPTION_CAP))
    users, out = float(min(seed_users, cap)), []
    for _ in range(ticks):
        users = min(cap, users + rate * users * (1 - users / cap))
        out.append(int(users))
    return out

def street_density(techs: List[Tech], population: int) -> Dict[str, float]:
    """Share of the population holding each era; used to prove nothing floods the streets."""
    d: Dict[str, float] = {}
    for t in techs:
        d[t.era] = d.get(t.era, 0.0) + t.copies / max(population, 1)
    return {k: round(v, 6) for k, v in d.items()}

def role_report(techs: List[Tech], incidents: Dict[str, Incident]) -> List[dict]:
    """Which rare items drive which past/future incidents (feeds the council)."""
    rows = []
    for t in techs:
        for r in t.roles:
            rows.append({"tech": t.tid, "era": t.era, "incident": r,
                         "when": incidents[r].when, "status": "OPEN"})
    return rows
