"""Embedded operations: the callable entry points a session uses.

Operations are deterministic given explicit inputs. They never authenticate,
never promote canon, and never call external services.
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional
from .kernel import Event, KernelError, Presence, Probability, WorldState


def boot_world(branch: str = "main", anchor: str = "") -> WorldState:
    return WorldState(branch=branch, anchor=anchor)


def register_presence(state: WorldState, **kwargs) -> Presence:
    p = Presence(**kwargs)
    state.add_presence(p)
    return p


def propose_event(state: WorldState, **kwargs) -> Event:
    """Create an Event without sampling it. Probability is required for sampling."""
    if "probability" in kwargs and isinstance(kwargs["probability"], dict):
        d = kwargs.pop("probability")
        kwargs["probability"] = Probability(**d)
    e = Event(**kwargs)
    return e


def review(state: WorldState, e: Event) -> Dict[str, Any]:
    return state.review_event(e)


def sample(state: WorldState, e: Event, seed: Any, elapsed_days: Optional[float] = None) -> Dict[str, Any]:
    return state.sample_event(e, seed=seed, elapsed_days=elapsed_days)


def feasible_actions(state: WorldState, presence_id: str, options: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return state.feasible_options(presence_id, options)


def comfort(state: WorldState, presence_id: str) -> Dict[str, str]:
    return state.assess_comfort(presence_id)


def divine_check(state: WorldState, law: str, jurisdiction: str) -> Dict[str, Any]:
    ok, reason = state.divine.may_exercise(law, jurisdiction)
    return {"allowed": ok, "reason": reason}


def set_divine_authority(state: WorldState, stage: str, laws: List[str], jurisdiction: str, active: bool) -> None:
    """Set divine authority; callers must establish this is a selected story fact."""
    from .kernel import DivineAuthority
    state.divine = DivineAuthority(stage=stage, controlled_laws=laws, jurisdiction=jurisdiction, active=active)


def advance(state: WorldState, ticks: int = 1) -> List[Dict[str, Any]]:
    return state.advance(ticks)


def snapshot(state: WorldState) -> Dict[str, Any]:
    """Read-only world snapshot for continuity review."""
    return {
        "branch": state.branch, "anchor": state.anchor, "tick": state.tick,
        "facts": dict(state.facts),
        "presences": {k: {"id": v.id, "kind": v.kind, "location": v.location,
                           "knowledge": dict(v.knowledge), "comfort": dict(v.comfort),
                           "goals": list(v.goals), "limits": list(v.limits)}
                      for k, v in state.presences.items()},
        "events_seen": sorted(state.seen_event_ids),
        "pending_effects": len(state.pending_effects),
        "divine_stage": state.divine.stage,
    }
