"""Holistic story pipeline: brief -> world state -> events -> story packet -> SAR.

Connects the living-world kernel to the storyflow SAR system so a writing
session can go from a user brief to a source-bound, continuity-checked story
packet ready for checkpoint review, without bypassing approval boundaries.

This module never authenticates, never promotes canon, and never writes to
the ledger. It prepares proposals only.
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional
from .kernel import Event, KernelError, Presence, Probability, WorldState
from .operations import (advance, boot_world, comfort, divine_check,
                          feasible_actions, propose_event, register_presence,
                          review, sample, set_divine_authority, snapshot)
from .fields import all_lens_reviews, review_event_fields


class PipelineError(ValueError):
    pass


def prepare_brief(brief: str, sources: List[str], branch: str = "main",
                   anchor: str = "") -> Dict[str, Any]:
    """Stage 1: validate a user brief and its source references."""
    if not brief or not brief.strip():
        raise PipelineError("brief required")
    if not sources:
        raise PipelineError("at least one source reference required")
    for s in sources:
        if not s or not s.strip():
            raise PipelineError("empty source reference")
    return {"brief": brief.strip(), "sources": list(sources), "branch": branch, "anchor": anchor}


def boot_from_brief(brief_data: Dict[str, Any]) -> WorldState:
    """Stage 2: boot a world state bound to the brief's branch/anchor."""
    return boot_world(branch=brief_data["branch"], anchor=brief_data["anchor"])


def add_presence_from_record(state: WorldState, record: Dict[str, Any]) -> Presence:
    """Stage 3: register a presence from a story record (character/animal/etc)."""
    required = ("id",)
    for k in required:
        if k not in record:
            raise PipelineError(f"presence record missing: {k}")
    kwargs = {k: v for k, v in record.items() if k in
              ("id", "kind", "goals", "limits", "knowledge", "comfort", "alive", "location")}
    return register_presence(state, **kwargs)


def propose_world_event(state: WorldState, **kwargs) -> Event:
    """Stage 4: propose an event; probability dict is converted.

    A proposal with no anchor inherits the state anchor. A proposal from a
different anchor stays different and the kernel rejects it.
    """
    if "probability" in kwargs and isinstance(kwargs["probability"], dict):
        d = kwargs.pop("probability")
        kwargs["probability"] = Probability(**d)
    if state.anchor and not kwargs.get("anchor"):
        kwargs["anchor"] = state.anchor
    return propose_event(state, **kwargs)


def review_and_sample(state: WorldState, e: Event, seed: Any,
                       elapsed_days: Optional[float] = None) -> Dict[str, Any]:
    """Stage 5: review eligibility, then sample if eligible."""
    r = review(state, e)
    if not r["eligible"]:
        return {"stage": "review", "eligible": False, "reasons": r["reasons"]}
    s = sample(state, e, seed=seed, elapsed_days=elapsed_days)
    return {"stage": "sample", **s}


def interdisciplinary_review(event_dict: Dict[str, Any], lenses: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Stage 6: run disciplinary field reviews on an event."""
    if lenses:
        return [review_event_fields(l, event_dict) for l in lenses]
    return all_lens_reviews(event_dict)


def produce_story_packet(state: WorldState, brief_data: Dict[str, Any],
                          events_sampled: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Stage 7: assemble a continuity-checked story packet for the session."""
    snap = snapshot(state)
    return {
        "schema": "BOOK-VACUA-STORY-PACKET/1",
        "brief": brief_data["brief"],
        "sources": brief_data["sources"],
        "branch": state.branch,
        "anchor": state.anchor,
        "tick": state.tick,
        "world_snapshot": snap,
        "events": events_sampled,
        "comfort": {pid: comfort(state, pid) for pid in state.presences},
        "pending_effects": len(state.pending_effects),
        "status": "OPEN_PROPOSAL",
        "note": "Packet is a proposal. Canon promotion requires user approval at checkpoint.",
    }


def to_sar_proposal(packet: Dict[str, Any], session_id: str, base_ledger_rev: str) -> Dict[str, Any]:
    """Stage 8: convert a story packet to a storyflow SAR proposal (not approved)."""
    entities = sorted(packet["world_snapshot"]["presences"].keys())
    if not entities:
        entities = ["vacua"]
    return {
        "sar_id": None,  # assigned by SAR.new_sar_id() at push time
        "session_id": session_id,
        "base_ledger_rev": base_ledger_rev,
        "kind": "event",
        "entities": entities,
        "content": packet["brief"],
        "origin": "assistant-proposal",
        "user_approved": False,
        "changes": {"world_tick": packet["tick"],
                     "events": [e.get("event_id") for e in packet["events"]]},
    }


def holistic_run(brief: str, sources: List[str], presences: List[Dict[str, Any]],
                  events: List[Dict[str, Any]], seed: Any = 42,
                  branch: str = "main", anchor: str = "",
                  lenses: Optional[List[str]] = None,
                  record_dir: Optional[str] = None) -> Dict[str, Any]:
    """Full pipeline: brief -> world -> events -> packet -> SAR proposal.

    With record_dir the run also writes one provenance record, so the same
    inputs and seed can be run again and compared.
    """
    brief_data = prepare_brief(brief, sources, branch, anchor)
    state = boot_from_brief(brief_data)
    for p in presences:
        add_presence_from_record(state, p)
    sampled = []
    for ev in events:
        e = propose_world_event(state, **dict(ev))
        result = review_and_sample(state, e, seed=seed)
        sampled.append(result)
    field_reviews = [interdisciplinary_review(ev, lenses) for ev in events]
    packet = produce_story_packet(state, brief_data, sampled)
    sar = to_sar_proposal(packet, session_id="session", base_ledger_rev="pending")
    result = {"packet": packet, "field_reviews": field_reviews, "sar_proposal": sar}
    if record_dir:
        from .provenance import run_record, write_record
        record = run_record(inputs={"brief": brief, "sources": sources,
                                    "presences": presences, "events": events,
                                    "branch": branch, "anchor": anchor},
                            outputs=result, seed=seed,
                            notes=["probabilities are fiction-calibrated or exploratory; no calibration is claimed"])
        result["run_record"] = record
        result["run_record_path"] = str(write_record(record, record_dir))
    return result
