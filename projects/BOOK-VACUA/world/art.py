"""Art and graphics pipeline: runs concurrently with chapter production.

As chapters are produced, art specs are generated in parallel: character
designs, scene compositions, panel briefs, and visual continuity tracking.
Maintains a consistent art style across the entire build.

This module produces art SPECIFICATIONS and image-generation prompts.
It does not generate images, does not call external APIs, and does not
publish anything. Output is an OPEN art proposal requiring review.
"""
from __future__ import annotations
from copy import deepcopy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from .crypto import StoryVault
from .assistant import detect_entities


# Established art direction (from WORKING-BIBLE visual direction records)
ART_STYLE = {
    "medium": "graphic novel / comic panel",
    "line_quality": "cinematic painterly realism; naturalistic anatomy and tactile weathered surfaces",
    "color_palette": {
        "primary": "charcoal, storm-gray, earthy brown, aged gold and restrained ivory",
        "accent": "selective warmth and purposeful ruby-red accents",
        "spiritual": "only source-supported supernatural light",
        "shadow": "soft directional light against deep shadows; preserve essential readability",
    },
    "mood": "scene-responsive emotional register; balance intimacy and scale, vulnerability and strength",
    "panel_style": "varied panel sizes; wide establishing shots; tight emotional close-ups",
    "reference_note": "BOV-VIS-001 and canon/BRAIN.md BOOK-VACUA-0001; likeness references must be inspected",
}


@dataclass
class CharacterDesign:
    """A character's consistent visual definition."""
    character_id: str
    physical: str = ""          # build, features, distinguishing marks
    costume_default: str = ""    # everyday clothing
    costume_alt: Dict[str, str] = field(default_factory=dict)  # situation -> costume
    expression_notes: str = ""   # key expressions to maintain
    color_association: str = ""  # dominant color for this character
    silhouette: str = ""         # distinctive silhouette description


# Source-backed working identity notes, not verified visual likeness references.
# Unknown appearance/wardrobe stays unresolved instead of inheriting invented designs.
DEFAULT_DESIGNS = [
    CharacterDesign(
        character_id="vacua",
        physical="Working Bible section 1: shaved/bald head, dark skin, lean muscular build; ear piercings and recorded arm tattoos. Exact likeness requires approved reference.",
        costume_default="UNKNOWN; select context-appropriate construction-work clothing from scene sources",
        expression_notes="State follows the scene; overwork versus earlier low-fatigue notes remains OPEN",
    ),
    CharacterDesign(
        character_id="rhoric",
        physical="Tiger; age and current scale require the selected thread anchor and source",
        costume_default="none (natural)",
        expression_notes="Preserve sourced physical and awareness state; do not add ear tufts",
    ),
    CharacterDesign(
        character_id="helena",
        physical="UNKNOWN; approved cover/reference required for likeness",
        costume_default="UNKNOWN; scene-dependent, not universal cover clothing",
        expression_notes="Preserve scene-specific motive, awareness and concealment",
    ),
    CharacterDesign(
        character_id="nephra",
        physical="UNKNOWN; approved likeness reference required",
        costume_default="UNKNOWN; source-bound role and situation",
        expression_notes="Composed maternal presentation may conceal exploitation; verify scene source",
    ),
]


@dataclass
class SceneArtSpec:
    """Art specification for a scene or panel."""
    scene_id: str
    chapter_ref: str = ""
    location: str = ""
    time_of_day: str = ""
    characters_present: List[str] = field(default_factory=list)
    composition: str = ""        # framing, camera angle, panel layout
    mood: str = ""
    key_action: str = ""
    visual_details: List[str] = field(default_factory=list)
    continuity_notes: List[str] = field(default_factory=list)


@dataclass
class ArtDirection:
    """The project's art direction, applied consistently."""
    style: Dict[str, Any] = field(default_factory=lambda: deepcopy(ART_STYLE))
    character_designs: Dict[str, CharacterDesign] = field(default_factory=dict)

    def register_design(self, d: CharacterDesign) -> None:
        self.character_designs[d.character_id] = deepcopy(d)

    def get_design(self, character_id: str) -> Optional[CharacterDesign]:
        return self.character_designs.get(character_id)


def generate_image_prompt(spec: SceneArtSpec, direction: ArtDirection) -> str:
    """Generate an image-generation prompt from a scene spec and art direction."""
    style = direction.style
    parts = []
    parts.append(f"{style['medium']} in {style['mood']} style")
    if spec.composition:
        parts.append(f"Composition: {spec.composition}")
    if spec.location:
        parts.append(f"Setting: {spec.location}")
    if spec.time_of_day:
        parts.append(f"Lighting: {spec.time_of_day}")
    chars = []
    for cid in spec.characters_present:
        d = direction.get_design(cid)
        if d:
            chars.append(f"{cid} ({d.physical}; {d.costume_default}; {d.color_association})")
        else:
            chars.append(cid)
    if chars:
        parts.append("Characters: " + "; ".join(chars))
    if spec.key_action:
        parts.append(f"Action: {spec.key_action}")
    if spec.mood:
        parts.append(f"Mood: {spec.mood}")
    if spec.visual_details:
        parts.append("Details: " + "; ".join(spec.visual_details))
    parts.append(f"Palette: {style['color_palette']['primary']} with {style['color_palette']['accent']} accents")
    parts.append(f"Line work: {style['line_quality']}")
    parts.append("Opaque, non-explicit clothing; preserve approved likeness, injuries, dirt, possessions and knowledge. Unknowns are not permission to invent. Final lettering stays editable outside artwork")
    if spec.continuity_notes:
        parts.append("Continuity: " + "; ".join(spec.continuity_notes))
    return ". ".join(parts)


def scene_spec_from_chapter(chapter_packet: Dict[str, Any],
                              direction: ArtDirection,
                              scene_index: int = 0) -> List[SceneArtSpec]:
    """Generate scene art specs from a chapter packet's beats."""
    structure = chapter_packet.get("chapter_structure", {})
    beats = structure.get("beats", [])
    specs = []
    chapter_id = chapter_packet.get("chapter_id") or hashlib.sha256(
        json.dumps(chapter_packet, sort_keys=True).encode()).hexdigest()[:16]
    for i, beat in enumerate(beats, start=scene_index):
        spec = SceneArtSpec(
            scene_id=f"{chapter_id}-scene-{i}",
            chapter_ref=structure.get("title_hint", "")[:60],
            characters_present=beat.get("entities", []),
            composition=beat.get("composition", "medium shot, eye level"),
            mood=beat.get("mood", direction.style["mood"]),
            key_action=beat.get("description", ""),
        )
        # continuity notes from character designs
        for cid in spec.characters_present:
            d = direction.get_design(cid)
            if d:
                spec.continuity_notes.append(f"{cid}: {d.expression_notes}")
        specs.append(spec)
    return specs


class ArtPipeline:
    """Concurrent art pipeline: chapter packet in, encrypted art specs out."""

    def __init__(self, passphrase: str, vault_salt_b64: Optional[str] = None):
        import base64
        salt = base64.b64decode(vault_salt_b64) if vault_salt_b64 else None
        self.vault = StoryVault(passphrase, salt)
        self.direction = ArtDirection()
        for d in DEFAULT_DESIGNS:
            self.direction.register_design(d)

    def produce_art_for_chapter(self, chapter_packet: Dict[str, Any]) -> Dict[str, Any]:
        """Generate art specs + prompts for a chapter packet, encrypted."""
        specs = scene_spec_from_chapter(chapter_packet, self.direction)
        prompts = [generate_image_prompt(s, self.direction) for s in specs]
        result = {
            "schema": "BOOK-VACUA-ART-PACKAGE/1",
            "status": "OPEN_ART_PROPOSAL",
            "art_style": self.direction.style,
            "character_designs": {
                cid: {"physical": d.physical, "costume": d.costume_default,
                       "colors": d.color_association, "expression": d.expression_notes}
                for cid, d in self.direction.character_designs.items()
            },
            "scene_specs": [
                {"scene_id": s.scene_id, "chapter": s.chapter_ref,
                 "location": s.location, "time": s.time_of_day,
                 "characters": s.characters_present, "composition": s.composition,
                 "mood": s.mood, "action": s.key_action,
                 "details": s.visual_details, "continuity": s.continuity_notes}
                for s in specs
            ],
            "image_prompts": prompts,
            "num_scenes": len(specs),
        }
        encrypted = self.vault.encrypt(result, purpose="art")
        return {"status": "OPEN_ART_PROPOSAL_ENCRYPTED",
                "salt_b64": self.vault.salt_b64,
                "encrypted_art_package": encrypted,
                "num_scenes": len(specs),
                "num_prompts": len(prompts)}

    def decrypt_art(self, encrypted: str) -> Dict[str, Any]:
        return self.vault.decrypt(encrypted, purpose="art")


def concurrent_chapter_and_art(passphrase: str, brief: str, sources: List[str],
                                 seed: Any = 42) -> Dict[str, Any]:
    """Legacy name: produce dependent chapter then art packages, both encrypted.

    Art depends on the chapter packet, so this is coupled, NOT concurrent execution.
    Use world.production for source-bound prose, panels and Perplexity round trips.
    """
    from .assistant import ChapterAssistant
    chapter_asst = ChapterAssistant(passphrase)
    art_pipe = ArtPipeline(passphrase)

    # produce chapter
    ch_result = chapter_asst.create_chapter(brief=brief, sources=sources, seed=seed)

    # produce art from the decrypted chapter packet
    packet = chapter_asst.decrypt_packet(ch_result["encrypted_packet"])
    art_result = art_pipe.produce_art_for_chapter(packet)

    return {
        "chapter": ch_result,
        "art": art_result,
        "concurrent": False,
        "coupled": True,
    }
