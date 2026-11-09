"""25 disciplinary field-review adapters.

Each adapter checks that the fields its lens requires are present on an
event or presence. Field presence is NOT semantic validation; an adapter
passing does not certify scientific or narrative validity.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple


@dataclass(frozen=True)
class FieldSpec:
    name: str
    required_fields: Tuple[str, ...]


LENS_FIELDS: List[FieldSpec] = [
    FieldSpec("biology_ecology", ("species_or_kind", "habitat", "behavior")),
    FieldSpec("physiology", ("exertion", "sleep", "sensory")),
    FieldSpec("afflictions_care", ("symptoms", "treatment_access", "adaptations")),
    FieldSpec("psychology", ("motive", "emotion", "coping")),
    FieldSpec("sociology", ("role", "network", "norms")),
    FieldSpec("anthropology", ("practices", "kinship", "material_culture")),
    FieldSpec("history", ("chronology", "precedents", "inherited_disputes")),
    FieldSpec("linguistics", ("language", "register", "ambiguity")),
    FieldSpec("politics", ("authority", "legitimacy", "factions")),
    FieldSpec("science_technology", ("observations", "models", "instruments")),
    FieldSpec("communication", ("sender", "audience", "medium")),
    FieldSpec("ethnomusicology", ("music_context", "participation", "transmission")),
    FieldSpec("folklore_symbolic", ("tellers", "variants", "motifs")),
    FieldSpec("artifacts_ancient_science", ("provenance", "dating", "makers")),
    FieldSpec("interdisciplinary_synthesis", ("linked_lenses", "explicit_causes")),
    FieldSpec("epistemology", ("knowledge_source", "confidence", "contrary_evidence")),
    FieldSpec("methodology_logic_of_inquiry", ("question", "method", "limits")),
    FieldSpec("phenomenology", ("first_person", "external_description")),
    FieldSpec("interpretive", ("interpretation", "competing_accounts")),
    FieldSpec("cross_cultural_symbolic", ("community", "period", "contested_meaning")),
    FieldSpec("ancient_artifact", ("material", "use", "preservation")),
    FieldSpec("events_happenings", ("causal_seed", "time_window")),
    FieldSpec("comfort_fit", ("physical", "emotional", "social")),
    FieldSpec("consequences_records", ("direct_effects", "delayed_effects", "who_bears_cost")),
    FieldSpec("divine_authority", ("stage", "law", "jurisdiction")),
]
assert len(LENS_FIELDS) == 25, "must be exactly 25 adapters"


def review_event_fields(lens: str, event: Dict[str, Any]) -> Dict[str, Any]:
    """Check an event carries the fields a lens requires."""
    spec = next((f for f in LENS_FIELDS if f.name == lens), None)
    if spec is None:
        return {"lens": lens, "pass": False, "missing": ["unknown lens"]}
    missing = [f for f in spec.required_fields if not event.get(f)]
    return {"lens": lens, "pass": not missing, "missing": missing}


def review_presence_fields(lens: str, presence: Dict[str, Any]) -> Dict[str, Any]:
    """Check a presence carries the fields a lens requires."""
    return review_event_fields(lens, presence)


def all_lens_reviews(event: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [review_event_fields(spec.name, event) for spec in LENS_FIELDS]
