"""Core world kernel: state, events, eligibility, sampling, effects.

Every numeric parameter must carry a basis label (evidence-informed,
fiction-calibrated, exploratory, unknown). Unknown inputs block calculation.
"""
from __future__ import annotations
import hashlib
import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

VALID_BASES = {"evidence-informed", "fiction-calibrated", "exploratory", "unknown"}


class KernelError(ValueError):
    pass


@dataclass
class Presence:
    """A person, animal, community, institution, environment or artifact."""
    id: str
    kind: str = "person"
    goals: List[str] = field(default_factory=list)
    limits: List[str] = field(default_factory=list)
    knowledge: Dict[str, str] = field(default_factory=dict)  # fact_id -> how known
    comfort: Dict[str, str] = field(default_factory=dict)  # dimension -> value/unknown
    alive: bool = True
    location: Optional[str] = None


@dataclass
class Probability:
    """A labelled probability with provenance."""
    value: float
    basis: str  # must be in VALID_BASES
    source: str = ""  # citation or rationale
    interval: str = ""  # per-encounter / hour / day

    def __post_init__(self):
        if self.basis not in VALID_BASES:
            raise KernelError(f"invalid basis: {self.basis}")
        if self.basis == "unknown":
            raise KernelError("unknown basis blocks calculation; supply a value or block the event")
        if not 0.0 <= self.value <= 1.0:
            raise KernelError("probability must be in [0,1]")
        if not self.interval:
            raise KernelError("interval required (per-encounter/hour/day)")


@dataclass
class Event:
    """A candidate occurrence; proposals are not occurrences until sampled."""
    event_id: str
    kind: str  # encounter, discovery, news, conflict, twist, ordinary, animal, quiet
    description: str
    branch: str = "main"
    anchor: str = ""  # thread anchor; must match the state anchor when one is set
    time_window: str = ""
    law: str = ""  # required for kind="divine"
    jurisdiction: str = ""  # required for kind="divine"
    prerequisites: List[str] = field(default_factory=list)
    prohibitions: List[str] = field(default_factory=list)
    probability: Optional[Probability] = None
    effects_immediate: Dict[str, Any] = field(default_factory=dict)
    effects_delayed: Dict[str, Any] = field(default_factory=dict)  # key -> (delay, effect)
    knowledge_deliveries: List[str] = field(default_factory=list)  # fact_ids this event makes knowable
    knowledge_targets: List[str] = field(default_factory=list)  # presence ids that learn them
    lenses: List[str] = field(default_factory=list)
    occurred: bool = False


@dataclass
class DivineAuthority:
    """Tracks Vacua's divine-law command; no pre-divinity access."""
    stage: str = "none"  # none, recognition, bounded-intervention, sustained-jurisdiction, contested
    controlled_laws: List[str] = field(default_factory=list)
    jurisdiction: Optional[str] = None
    active: bool = False

    def may_exercise(self, law: str, jurisdiction: str) -> Tuple[bool, str]:
        if self.stage == "none":
            return False, "pre-divinity: no law command"
        if law not in self.controlled_laws:
            return False, f"law not controlled: {law}"
        if jurisdiction != self.jurisdiction:
            return False, f"outside jurisdiction: {jurisdiction}"
        if not self.active:
            return False, "authority not activated"
        return True, "authorized"


INTERVAL_UNIT_DAYS = {"per-encounter": 0.0, "per-hour": 1.0 / 24.0, "per-day": 1.0}


def odds_for_elapsed(probability: Probability, elapsed_days: Optional[float] = None) -> float:
    """Odds that the event happens at least once over the elapsed window.

    The stored value is the odds for one interval. A story that advances two
    days rolls once for two days, not twice for one day.
    """
    value = probability.value
    if elapsed_days is None:
        return value
    if elapsed_days < 0:
        raise KernelError("elapsed_days cannot be negative")
    unit = INTERVAL_UNIT_DAYS.get(probability.interval)
    if unit is None:
        raise KernelError(f"unknown interval: {probability.interval}")
    if unit == 0.0 or elapsed_days == 0:
        return value
    return 1.0 - (1.0 - value) ** (elapsed_days / unit)


class WorldState:
    """Mutable world model. Facts are keyed; knowledge is per-presence."""

    def __init__(self, branch: str = "main", anchor: str = ""):
        self.branch = branch
        self.anchor = anchor
        self.tick: int = 0
        self.facts: Dict[str, str] = {}
        self.presences: Dict[str, Presence] = {}
        self.events: Dict[str, Event] = {}
        self.pending_effects: List[Tuple[int, str, str, Any]] = []  # (due_tick, event_id, key, value)
        self.prohibitions: set = set()
        self.seen_event_ids: set = set()
        self.divine: DivineAuthority = DivineAuthority()

    def add_presence(self, p: Presence) -> None:
        if p.id in self.presences:
            raise KernelError(f"duplicate presence id: {p.id}")
        self.presences[p.id] = p

    def set_fact(self, key: str, value: str) -> None:
        self.facts[key] = value

    def review_event(self, e: Event) -> Dict[str, Any]:
        """Check eligibility WITHOUT sampling. Returns pass/fail reasons."""
        reasons: List[str] = []
        if e.event_id in self.seen_event_ids:
            reasons.append("duplicate event id (replay protection)")
        if e.branch != self.branch:
            reasons.append(f"branch mismatch: {e.branch} != {self.branch}")
        if self.anchor:
            if not e.anchor:
                reasons.append(f"event has no anchor; state anchor is {self.anchor}")
            elif e.anchor != self.anchor:
                reasons.append(f"anchor mismatch: {e.anchor} != {self.anchor}")
        if e.probability is None:
            reasons.append("no probability supplied")
        for prereq in e.prerequisites:
            if prereq not in self.facts:
                reasons.append(f"missing prerequisite fact: {prereq}")
        for prohibition in e.prohibitions:
            if prohibition in self.facts or prohibition in self.prohibitions:
                reasons.append(f"prohibited by: {prohibition}")
        if e.kind == "divine":
            allowed, why = self.divine.may_exercise(e.law, e.jurisdiction)
            if not allowed:
                reasons.append(f"divine event not authorized: {why}")
        if e.knowledge_targets and not e.knowledge_deliveries:
            reasons.append("knowledge targets given but no knowledge deliveries")
        for fact_id in e.knowledge_deliveries:
            if fact_id not in self.facts:
                reasons.append(f"knowledge delivery names unknown fact: {fact_id}")
        for pid in e.knowledge_targets:
            if pid not in self.presences:
                reasons.append(f"knowledge target is not a presence: {pid}")
        if len(set(e.knowledge_targets)) != len(e.knowledge_targets):
            reasons.append("duplicate knowledge target")
        return {"event_id": e.event_id, "eligible": not reasons, "reasons": reasons}

    def sample_event(self, e: Event, seed: Any, elapsed_days: Optional[float] = None) -> Dict[str, Any]:
        """Seeded sampling. Never reroll for a desired outcome.

        With no elapsed_days the stored interval odds are used, as before.
        With elapsed_days the odds cover the whole advanced window.
        """
        if e.event_id in self.seen_event_ids:
            return {"event_id": e.event_id, "outcome": "ALREADY_SEEN", "roll": None}
        review = self.review_event(e)
        if not review["eligible"]:
            return {"event_id": e.event_id, "outcome": "INELIGIBLE", "reasons": review["reasons"], "roll": None}
        digest = hashlib.sha256(f"{seed}:{e.event_id}:{self.tick}".encode()).digest()
        rng = random.Random(int.from_bytes(digest[:8], "big"))
        roll = rng.random()
        odds = odds_for_elapsed(e.probability, elapsed_days)
        occurred = roll < odds
        self.seen_event_ids.add(e.event_id)
        self.events[e.event_id] = e
        if occurred:
            e.occurred = True
            self._apply_immediate(e)
            self._schedule_delayed(e)
            self._deliver_knowledge(e)
        return {"event_id": e.event_id, "outcome": "OCCURRED" if occurred else "NO_EVENT",
                "roll": roll, "probability": e.probability.value, "odds": odds,
                "elapsed_days": elapsed_days, "basis": e.probability.basis}

    def _apply_immediate(self, e: Event) -> None:
        for key, value in e.effects_immediate.items():
            self.set_fact(key, str(value))

    def _schedule_delayed(self, e: Event) -> None:
        for key, (delay, value) in e.effects_delayed.items():
            self.pending_effects.append((self.tick + int(delay), e.event_id, key, value))
        self.pending_effects.sort(key=lambda x: x[0])

    def _deliver_knowledge(self, e: Event) -> None:
        """Teach only the presences this event names.

        A fact in the world is not knowledge. A presence learns it only when an
        event names that presence. No target means the event teaches nobody.
        """
        for fact_id in e.knowledge_deliveries:
            for pid in e.knowledge_targets:
                self.presences[pid].knowledge.setdefault(fact_id, f"event:{e.event_id}")

    def feasible_options(self, presence_id: str, options: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Filter options by presence limits and facts; preserve motives."""
        p = self.presences.get(presence_id)
        if p is None:
            raise KernelError(f"unknown presence: {presence_id}")
        if not p.alive:
            return []
        out = []
        for opt in options:
            blockers = []
            for limit in p.limits:
                if limit in opt.get("requires", []):
                    blockers.append(limit)
            for req in opt.get("requires", []):
                if req not in self.facts:
                    blockers.append(f"missing fact: {req}")
            if not blockers:
                out.append(opt)
        return out

    def assess_comfort(self, presence_id: str) -> Dict[str, str]:
        """Return comfort dimensions; 'unknown' is a valid answer."""
        p = self.presences.get(presence_id)
        if p is None:
            raise KernelError(f"unknown presence: {presence_id}")
        return dict(p.comfort)

    def advance(self, ticks: int = 1) -> List[Dict[str, Any]]:
        """Advance world clock; fire due delayed effects."""
        fired: List[Dict[str, Any]] = []
        for _ in range(ticks):
            self.tick += 1
            due = [x for x in self.pending_effects if x[0] <= self.tick]
            self.pending_effects = [x for x in self.pending_effects if x[0] > self.tick]
            for due_tick, event_id, key, value in due:
                self.set_fact(key, str(value))
                fired.append({"tick": due_tick, "event_id": event_id, "key": key, "value": value})
        return fired
