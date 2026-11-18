"""Story Council: a deterministic preference ranking over OPEN story decisions.

Six weighted lenses score subjective attributes supplied by the caller. This is
not independent debate, a measured quality estimate, or source verification.
Written alternatives, counterarguments and review evidence must be supplied
separately. Source references here are attribution strings, not verified facts.

Authority boundary: the council may produce a WORKING_SELECTION when the user's
editorial delegation (BOOK-VACUA-EDITORIAL-20261105-A) applies. It never emits
LOCKED or RETIRED; only the user can promote canon. No network, no source writes.
Margins below 0.05 require Vacua; this is an editorial cutoff, not confidence.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List

LENSES: Dict[str, Dict[str, float]] = {
    # lens -> weights over declared option attributes (each attribute in 0..1)
    "continuity": {"source_support": 0.6, "low_invention": 0.4},
    "character_depth": {"character_reveal": 0.7, "source_support": 0.3},
    "visual_drama": {"visual_strength": 0.8, "readability": 0.2},
    "world_intrigue": {"intrigue": 0.8, "low_invention": 0.2},
    "reader_clarity": {"readability": 0.7, "low_invention": 0.3},
    "canon_safety": {"low_invention": 0.5, "source_support": 0.5},
}
ATTRIBUTES = {a for w in LENSES.values() for a in w}
FORBIDDEN_STATUSES = {"LOCKED", "RETIRED"}
DISSENT_GAP = 0.25  # lens prefers another option by at least this margin
MIN_SELECTION_MARGIN = 0.05  # compare the reported four-decimal margin


@dataclass
class Option:
    option_id: str
    summary: str
    attributes: Dict[str, float]
    source_refs: List[str]
    intrigue_seeds: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)

    def validate(self) -> None:
        missing = ATTRIBUTES - set(self.attributes)
        if missing:
            raise ValueError(f"{self.option_id}: missing attributes {sorted(missing)}")
        for k, v in self.attributes.items():
            if k not in ATTRIBUTES or not 0.0 <= float(v) <= 1.0:
                raise ValueError(f"{self.option_id}: bad attribute {k}={v}")
        if not self.source_refs:
            raise ValueError(f"{self.option_id}: options must cite at least one source")


@dataclass
class Question:
    question_id: str
    prompt: str
    blocks: List[str]
    options: List[Option]


def _lens_score(lens: str, opt: Option) -> float:
    return round(sum(w * float(opt.attributes[a]) for a, w in LENSES[lens].items()), 4)


def debate(q: Question, delegated: bool = True) -> dict:
    if len(q.options) < 2:
        raise ValueError(f"{q.question_id}: a debate needs at least two options")
    ids = [o.option_id for o in q.options]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{q.question_id}: duplicate option ids")
    for o in q.options:
        o.validate()

    scores = {o.option_id: {l: _lens_score(l, o) for l in LENSES} for o in q.options}
    totals = {k: round(sum(v.values()) / len(LENSES), 4) for k, v in scores.items()}
    ranking = sorted(ids, key=lambda k: (-totals[k], k))
    winner = ranking[0]

    arguments, dissent = [], []
    for lens in LENSES:
        pref = max(ids, key=lambda k: (scores[k][lens], k == winner))
        arguments.append({"lens": lens, "prefers": pref, "score": scores[pref][lens]})
        gap = round(scores[pref][lens] - scores[winner][lens], 4)
        if pref != winner and gap >= DISSENT_GAP:
            dissent.append({"lens": lens, "prefers": pref, "margin": gap})

    by_id = {o.option_id: o for o in q.options}
    margin = round(totals[winner] - totals[ranking[1]], 4)
    status = "WORKING_SELECTION" if delegated and margin >= MIN_SELECTION_MARGIN else "NEEDS_VACUA"
    assert status not in FORBIDDEN_STATUSES
    # Runner-up seeds are kept: losing options still feed the world.
    seeds = [{"from": oid, "seed": s} for oid in ranking for s in by_id[oid].intrigue_seeds]
    card = {
        "question_id": q.question_id,
        "prompt": q.prompt,
        "affected_panels": q.blocks,
        "unblocks": [],  # compatibility key: scores never clear production gates
        "review_gate": "NOT_CHECKED",
        "method": "SUBJECTIVE_WEIGHTED_PREFERENCE",
        "status": status,
        "selection": winner,
        "selection_summary": by_id[winner].summary,
        "margin": margin,
        "totals": totals,
        "ranking": ranking,
        "arguments": arguments,
        "dissent": dissent,
        "risks": by_id[winner].risks,
        "source_refs": by_id[winner].source_refs,
        "intrigue_seeds": seeds,
        "authority": "Working editorial selection only. No art, reader, release or canon gate is cleared. Canon LOCK/RETIRE requires Vacua.",
    }
    card["digest"] = hashlib.sha256(
        json.dumps(card, sort_keys=True).encode()).hexdigest()
    return card


def load_docket(path: str) -> List[Question]:
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    return [Question(q["question_id"], q["prompt"], q["blocks"],
                     [Option(**o) for o in q["options"]]) for q in raw["questions"]]


def run_docket(path: str, delegated: bool = True) -> dict:
    cards = [debate(q, delegated) for q in load_docket(path)]
    candidates = sorted({p for c in cards if c["status"] == "WORKING_SELECTION" for p in c["affected_panels"]})
    return {"cards": cards, "panels_unblocked": [],
            "panels_with_working_choices": candidates,
            "requires_evidence_review": True,
            "needs_vacua": [c["question_id"] for c in cards if c["status"] == "NEEDS_VACUA"]}


if __name__ == "__main__":  # python -m world.council world/examples/council_docket.json
    import sys
    print(json.dumps(run_docket(sys.argv[1]), indent=2))
