"""Storyflow circuits: deterministic conflict resolution.

Nine rules, applied in a fixed order, so the same inbox always produces the
same ledger. Nothing is ever discarded, and canon is never overwritten:
contradictions and LOCKED touches become variants.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .sar import SAR
from .ledger import Ledger

ACTIONS = (
    "DEDUPE",        # 1 same content hash -> merge provenance
    "FOLD",          # 2 same beat, same entities -> attach as detail
    "ECHO",          # 3 same beat, different storyline -> keep + link
    "APPEND",        # 4 new and compatible -> canon entry
    "UNPLACED",      # 5 no usable time anchor -> canon, unplaced pool
    "FAST_FORWARD",  # 6 revision on a matching base rev
    "MERGE",         # 7 revision, base moved -> 3-way merge of changes
    "VARIANT",       # 8 unmergeable or contradicting -> parallel version
    "LOCKED_VARIANT", # 9 touches LOCKED -> variant + notice to Vacua
)


@dataclass
class Decision:
    action: str
    target_id: Optional[str] = None
    reason: str = ""


def _classify_candidate(sar: SAR, ledger: Ledger) -> Decision:
    """Rules in order. First match wins.

    Revisions are classified before hash-dedupe: a revision's identity is its
    target plus its changes, not its content text, so a revision that quotes
    the original passage verbatim must not be swallowed as a duplicate.
    """
    # Rules 6-9 govern revisions; they need a target before overlap checks
    if sar.kind == "revision":
        target = ledger.get(sar.supersedes)
        if target is None:
            return Decision("VARIANT", None, "revision target not found")
        if target["status"] == "LOCKED":
            return Decision("LOCKED_VARIANT", target["entry_id"],
                            "target entry is LOCKED")
        if target.get("superseded_by"):
            # Rule 7: a competing revision already landed on this entry.
            # Merge into the current head unless both changed the same
            # field with different values; that clash becomes a variant.
            head = ledger.get(target["superseded_by"]) or target
            clash = _clashes(sar, head)
            if clash:
                return Decision("VARIANT", head["entry_id"],
                                f"concurrent edits conflict on: {clash}")
            return Decision("MERGE", head["entry_id"],
                            "concurrent revision; merging into current head")
        # Rule 6: no competing edit -> fast-forward
        return Decision("FAST_FORWARD", target["entry_id"],
                        "no competing revision for this entry")

    # Rule 1: exact duplicate
    dup = ledger.find_by_hash(sar.content_hash)
    if dup is not None:
        return Decision("DEDUPE", dup["entry_id"],
                       "content hash already in ledger")

    # Rules 2-3: semantic overlap
    similar = ledger.find_similar(sar)
    if similar is not None:
        same_story = set(similar["entities"]) & set(sar.entities) and (
            (similar.get("time_anchor") or {}).get("thread")
            == (sar.time_anchor or {}).get("thread")
        )
        if same_story:
            return Decision("FOLD", similar["entry_id"],
                            "same beat in the same storyline")
        return Decision("ECHO", similar["entry_id"],
                        "same beat reused in another storyline")

    # Rule 5: no usable placement
    anchor = sar.time_anchor
    if anchor is None or anchor.get("confidence") == "low" or not (
        anchor.get("after") or anchor.get("before") or anchor.get("thread")
    ):
        return Decision("UNPLACED", None, "no confident time anchor")

    # Rule 4: new and compatible
    return Decision("APPEND", None, "new compatible addition")


def _clashes(sar: SAR, head: dict) -> Optional[str]:
    """Fields two concurrent revisions both changed with different values."""
    if not sar.changes or not head.get("applied_changes"):
        return None
    clash = {
        k for k in set(sar.changes) & set(head["applied_changes"])
        if sar.changes[k] != head["applied_changes"][k]
    }
    return ", ".join(sorted(clash)) or None


def _apply_candidate(sar: SAR, ledger: Ledger, decision: Decision) -> dict:
    """Execute a decision against the ledger. Returns the affected record."""
    if decision.action == "DEDUPE":
        return ledger.dedupe(sar)
    if decision.action == "FOLD":
        target = ledger.get(decision.target_id)
        return ledger.fold(sar, target)
    if decision.action == "ECHO":
        original = ledger.get(decision.target_id)
        status = "CANON" if sar.user_approved else "OPEN"
        return ledger.echo(sar, original, status)
    if decision.action == "UNPLACED":
        return ledger.unplace(sar)
    if decision.action == "APPEND":
        status = "CANON" if sar.user_approved else "OPEN"
        return ledger.append(sar, status)
    if decision.action == "FAST_FORWARD":
        entry = ledger.fast_forward(sar)
        entry["applied_changes"] = dict(sar.changes or {})
        return entry
    if decision.action == "MERGE":
        target = ledger.get(decision.target_id)
        for key, value in (sar.changes or {}).items():
            target[key] = value
        target.setdefault("applied_changes", {}).update(sar.changes or {})
        target["provenance"].append(sar.sar_id)
        ledger.data["processed_sars"].add(sar.sar_id)
        return target
    if decision.action == "VARIANT":
        target = ledger.get(decision.target_id) if decision.target_id else None
        if target is None:
            # revision pointed at a missing entry: preserve as standalone variant
            return ledger.add_variant(sar, {"entry_id": "(missing)"}, decision.reason)
        return ledger.add_variant(sar, target, decision.reason)
    if decision.action == "LOCKED_VARIANT":
        target = ledger.get(decision.target_id)
        variant = ledger.add_variant(sar, target, decision.reason)
        ledger.notice(
            f"SAR {sar.sar_id} targets LOCKED entry {target['entry_id']}; "
            "kept as variant, LOCKED text untouched. Requires Vacua's decision."
        )
        return variant
    raise ValueError(f"unknown action {decision.action!r}")


# Protected records cannot receive automatic details, provenance, or links.
PROTECTED_STATUSES = frozenset({"LOCKED", "RETIRED", "SUPERSEDED"})
ALLOWED_ORIGINS = frozenset({"user", "assistant-proposal"})


def _validate_boundary(sar: SAR) -> None:
    """Validate structure; do not authenticate approval here."""
    sar.validate()

    if type(sar.user_approved) is not bool:
        raise ValueError("user_approved must be a boolean")

    if sar.origin not in ALLOWED_ORIGINS:
        raise ValueError("unsupported SAR origin")

    if sar.user_approved and sar.origin != "user":
        raise ValueError("assistant proposals cannot grant approval")

    if sar.kind == "revision":
        if type(sar.supersedes) is not str or not sar.supersedes.strip():
            raise ValueError("revision requires a target")

        if type(sar.changes) is not dict or not sar.changes:
            raise ValueError("revision requires a non-empty changes object")


def _revision_proposal(sar: SAR, ledger: Ledger) -> Decision:
    """Preserve revisions without modifying any existing entry."""
    target = ledger.get(sar.supersedes)

    if target is None:
        return Decision(
            "VARIANT",
            None,
            "revision target missing; preserved for review",
        )

    if target.get("status") == "LOCKED":
        return Decision(
            "LOCKED_VARIANT",
            target["entry_id"],
            "LOCKED target; explicit reviewed promotion required",
        )

    return Decision(
        "VARIANT",
        target["entry_id"],
        "revision preserved; automatic promotion and merge disabled "
        "pending verified approval and base-revision checks",
    )


def classify(sar: SAR, ledger: Ledger) -> Decision:
    """Classify without allowing proposals to mutate approved records."""
    _validate_boundary(sar)

    # Never reach the old FAST_FORWARD or MERGE branches.
    if sar.kind == "revision":
        return _revision_proposal(sar, ledger)

    decision = _classify_candidate(sar, ledger)

    # These operations all mutate an existing target:
    # DEDUPE adds provenance, FOLD adds details, ECHO adds a backlink.
    if decision.action in {"DEDUPE", "FOLD", "ECHO"}:
        target = ledger.get(decision.target_id)
        if target is None:
            raise ValueError("classified target no longer exists")

        status = target.get("status")

        if status == "LOCKED":
            return Decision(
                "LOCKED_VARIANT",
                target["entry_id"],
                "automatic mutation of LOCKED entry blocked",
            )

        if status in PROTECTED_STATUSES:
            return Decision(
                "VARIANT",
                target["entry_id"],
                "protected historical entry; preserved separately",
            )

        if status == "CANON" and sar.user_approved is not True:
            return Decision(
                "VARIANT",
                target["entry_id"],
                "unapproved input cannot modify an approved entry",
            )

    return decision


def apply(sar: SAR, ledger: Ledger, decision: Decision) -> dict:
    """Recheck policy immediately before applying the decision."""
    expected = classify(sar, ledger)

    if (
        decision.action != expected.action
        or decision.target_id != expected.target_id
    ):
        raise ValueError(
            "stale or unauthorized decision; classify again"
        )

    if expected.action in {"FAST_FORWARD", "MERGE"}:
        raise ValueError("automatic revision promotion is disabled")

    # Use the newly computed reason, not caller-supplied decision text.
    return _apply_candidate(sar, ledger, expected)
