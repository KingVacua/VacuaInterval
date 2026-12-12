"""Chapter creation assistant: minimal-effort story production.

The user provides a brief description; the assistant handles world boot,
presence registration, event proposal, sampling, interdisciplinary review,
chapter structure, and encrypted packaging. The user reviews the result.

Preserves all boundaries: no authentication bypass, no auto-canon promotion,
no external writes. Output is an encrypted OPEN proposal.
"""
from __future__ import annotations
import re
from typing import Any, Dict, List, Optional
from .crypto import StoryVault, new_vault
from .kernel import Event, WorldState
from .operations import (advance, boot_world, comfort, divine_check,
                          feasible_actions, propose_event, register_presence,
                          review, sample, set_divine_authority, snapshot)
from .pipeline import (add_presence_from_record, boot_from_brief,
                        interdisciplinary_review, prepare_brief,
                        produce_story_packet, propose_world_event,
                        review_and_sample, to_sar_proposal)
from .fields import all_lens_reviews

# Default presences from the established story world
DEFAULT_PRESENCES = [
    {"id": "vacua", "kind": "person", "goals": ["survive", "construction_work"],
     "limits": ["pre-release_non_resistance_is_anchor_dependent"], "comfort": {"physical": "unknown", "emotional": "unknown"}},
    {"id": "rhoric", "kind": "animal_tiger", "goals": ["rest", "grow"],
     "comfort": {"physical": "unknown", "emotional": "unknown"}},
    {"id": "helena", "kind": "person", "goals": ["advance_in_cult", "find_vacua"],
     "limits": [], "comfort": {"physical": "alert", "emotional": "determined"}},
    {"id": "nephra", "kind": "person", "goals": ["maintain_control"],
     "limits": [], "comfort": {"physical": "composed", "emotional": "guarded"}},
]

# Event kind templates for auto-proposal
EVENT_TEMPLATES = {
    "quiet": {"kind": "quiet", "description": "an uneventful interval",
               "probability": {"value": 0.7, "basis": "fiction-calibrated", "interval": "per-day"}},
    "encounter": {"kind": "encounter", "description": "an unexpected meeting",
                   "probability": {"value": 0.5, "basis": "fiction-calibrated", "interval": "per-day"}},
    "news": {"kind": "news", "description": "news reaches a presence",
             "probability": {"value": 0.4, "basis": "exploratory", "interval": "per-day"}},
    "discovery": {"kind": "discovery", "description": "something is found",
                  "probability": {"value": 0.3, "basis": "exploratory", "interval": "per-day"}},
    "conflict": {"kind": "conflict", "description": "tension or dispute",
                 "probability": {"value": 0.35, "basis": "exploratory", "interval": "per-day"}},
    "twist": {"kind": "twist", "description": "a seeded reversal",
              "probability": {"value": 0.2, "basis": "exploratory", "interval": "per-day"}},
    "animal": {"kind": "animal", "description": "animal behavior observed",
               "probability": {"value": 0.6, "basis": "fiction-calibrated", "interval": "per-day"}},
    "world": {"kind": "ordinary", "description": "a wider world happening",
              "probability": {"value": 0.5, "basis": "exploratory", "interval": "per-day"}},
}


class AssistantError(ValueError):
    pass


def detect_entities(brief: str) -> List[str]:
    """Detect presence ids mentioned in a brief."""
    found = []
    for p in DEFAULT_PRESENCES:
        if re.search(r"\b" + re.escape(p["id"]) + r"\b", brief, re.IGNORECASE):
            found.append(p["id"])
    return found if found else ["vacua"]


def auto_events(brief: str, entities: List[str], max_events: int = 4) -> List[Dict[str, Any]]:
    """Auto-propose events based on keywords in the brief."""
    events = []
    bl = brief.lower()
    # always include a quiet/ordinary baseline
    events.append({"event_id": "auto-quiet", **EVENT_TEMPLATES["quiet"]})
    if any(w in bl for w in ("discover", "find", "found", "reveal", "hidden")):
        events.append({"event_id": "auto-discovery", **EVENT_TEMPLATES["discovery"]})
    if any(w in bl for w in ("news", "rumor", "hear", "learn", "told")):
        events.append({"event_id": "auto-news", **EVENT_TEMPLATES["news"]})
    if any(w in bl for w in ("fight", "conflict", "argue", "tension", "dispute")):
        events.append({"event_id": "auto-conflict", **EVENT_TEMPLATES["conflict"]})
    if any(w in bl for w in ("twist", "reveal", "unexpected", "sudden", "shock")):
        events.append({"event_id": "auto-twist", **EVENT_TEMPLATES["twist"]})
    if any(w in bl for w in ("rhoric", "tiger", "animal", "cat")):
        events.append({"event_id": "auto-animal", **EVENT_TEMPLATES["animal"]})
    if any(w in bl for w in ("world", "kingdom", "city", "town", "village", "politic")):
        events.append({"event_id": "auto-world", **EVENT_TEMPLATES["world"]})
    if any(w in bl for w in ("meet", "encounter", "arrive", "visit", "approach")):
        events.append({"event_id": "auto-encounter", **EVENT_TEMPLATES["encounter"]})
    return events[:max_events]


def generate_chapter_structure(brief: str, entities: List[str],
                                 events_sampled: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Generate a chapter structure (outline) from brief and sampled events."""
    beats = []
    for i, ev in enumerate(events_sampled, 1):
        if ev.get("outcome") == "OCCURRED":
            beats.append({"beat": i, "type": ev.get("event_id", f"ev{i}"),
                          "description": f"Simulation candidate {ev.get('event_id')}; NOT an established story occurrence",
                          "entities": entities})
        elif ev.get("outcome") == "NO_EVENT":
            beats.append({"beat": i, "type": "quiet",
                          "description": "Quiet simulation candidate; no selected story time advances",
                          "entities": entities})
    if not beats:
        beats.append({"beat": 1, "type": "quiet",
                       "description": "Quiet candidate; story clock remains unchanged",
                       "entities": entities})
    return {
        "schema": "BOOK-VACUA-CHAPTER-STRUCTURE/1",
        "title_hint": brief[:80],
        "beats": beats,
        "num_beats": len(beats),
        "entities": entities,
    }


class ChapterAssistant:
    """High-level assistant: brief in, encrypted chapter packet out."""

    def __init__(self, passphrase: str, vault_salt_b64: Optional[str] = None):
        import base64
        salt = base64.b64decode(vault_salt_b64) if vault_salt_b64 else None
        self.vault = StoryVault(passphrase, salt)

    def create_chapter(self, brief: str, sources: List[str],
                        presences: Optional[List[Dict[str, Any]]] = None,
                        events: Optional[List[Dict[str, Any]]] = None,
                        seed: Any = 42, branch: str = "main", anchor: str = "",
                        ticks: int = 0,
                        lenses: Optional[List[str]] = None) -> Dict[str, Any]:
        """Create a chapter packet from a brief with minimal user input."""
        if not brief or not brief.strip():
            raise AssistantError("brief required")
        brief = brief.strip()
        entities = detect_entities(brief)
        if presences is None:
            presences = [p for p in DEFAULT_PRESENCES if p["id"] in entities] or DEFAULT_PRESENCES[:1]
        if events is None:
            events = auto_events(brief, entities)

        # Run the holistic pipeline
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

        # advance world time
        fired = advance(state, ticks=ticks)

        # generate chapter structure
        structure = generate_chapter_structure(brief, entities, sampled)

        # assemble packet
        packet = produce_story_packet(state, brief_data, sampled)
        packet["chapter_structure"] = structure
        packet["simulation_only"] = True
        packet["story_time_advanced"] = False
        packet["field_reviews"] = field_reviews
        packet["delayed_effects_fired"] = fired
        packet["comfort_report"] = {pid: comfort(state, pid) for pid in state.presences}

        # SAR proposal
        sar = to_sar_proposal(packet, session_id="assistant", base_ledger_rev="pending")

        # encrypt the whole thing; each blob records its own purpose
        encrypted_packet = self.vault.encrypt(packet, purpose="packet")
        encrypted_sar = self.vault.encrypt(sar, purpose="sar")
        encrypted_structure = self.vault.encrypt(structure, purpose="structure")

        return {
            "status": "OPEN_PROPOSAL_ENCRYPTED",
            "salt_b64": self.vault.salt_b64,
            "encrypted_packet": encrypted_packet,
            "encrypted_sar_proposal": encrypted_sar,
            "encrypted_chapter_structure": encrypted_structure,
            "entities": entities,
            "num_events": len(sampled),
            "num_occurred": sum(1 for s in sampled if s.get("outcome") == "OCCURRED"),
            "num_beats": structure["num_beats"],
        }

    def decrypt_packet(self, encrypted: str) -> Dict[str, Any]:
        return self.vault.decrypt(encrypted, purpose="packet")

    def decrypt_sar(self, encrypted: str) -> Dict[str, Any]:
        return self.vault.decrypt(encrypted, purpose="sar")

    def decrypt_structure(self, encrypted: str) -> Dict[str, Any]:
        return self.vault.decrypt(encrypted, purpose="structure")


def quick_chapter(passphrase: str, brief: str, sources: List[str],
                   seed: Any = 42) -> Dict[str, Any]:
    """One-call chapter creation: brief in, encrypted packet out."""
    assistant = ChapterAssistant(passphrase)
    return assistant.create_chapter(brief=brief, sources=sources, seed=seed)
