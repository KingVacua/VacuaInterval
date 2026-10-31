"""Storyflow steps: push and pull.

Push and pull are deliberately tiny, because they run inside writing sessions.
Push appends one atomic file per SAR to this session's own inbox directory -
unique paths, so two sessions can never overwrite each other. Pull reads the
ledger and returns only the packet relevant to the requested entities.
"""
from __future__ import annotations

from typing import Any, Dict, List

from .drivers import LocalFS
from .ledger import Ledger
from .sar import SAR


def push(driver: LocalFS, sars: List[SAR]) -> Dict[str, Any]:
    """Append SARs to this session's inbox. Idempotent per SAR id."""
    written, skipped = [], []
    for sar in sars:
        path = sar.save(driver)  # raises on invalid or colliding records
        written.append(path)
    return {"pushed": len(written), "paths": written, "skipped": skipped}


def pull(driver: LocalFS, entities: List[str]) -> Dict[str, Any]:
    """Relevant entries, variants, unplaced beats, and notices."""
    ledger = Ledger.load(driver)
    return ledger.packet(entities)


def checkpoint_prompt(tray: List[SAR]) -> str:
    """The one question a session asks at a stopping point."""
    if not tray:
        return "Nothing new in the tray."
    kinds = ", ".join(sorted({s.kind for s in tray}))
    return (
        "This looks ready to preserve. Is it ready for the GitHub deposit now, "
        f"or would you like to add more first? ({len(tray)} addition(s): {kinds})"
    )
