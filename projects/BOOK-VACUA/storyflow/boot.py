"""Storyflow bootloader.

Boot runs at the top of any session that wants to participate in cross-session
capture. It verifies the install, pulls the session's working packet, and
creates the session tray. Total cost: one ledger read plus one directory
listing - small enough not to burden a session that then writes all day.
"""
from __future__ import annotations

from typing import Any, Dict, List

from .drivers import LocalFS
from .ledger import Ledger
from .steps import pull

PROTOCOL_VERSION = "0.1"
BOOT_CONTRACT = (
    "storyflow v0.1: pull on start, develop freely, checkpoint before deposit. "
    "Nothing is discarded; contradictions become variants; LOCKED needs Vacua."
)


class BootError(RuntimeError):
    pass


def bootstrap(driver: LocalFS, session_id: str,
              entities: List[str]) -> Dict[str, Any]:
    """One call: verify, pull, prepare the tray."""
    problems = []
    if not driver.exists("storyflow"):
        problems.append("storyflow/ directory missing")
    if not driver.exists("storyflow/ledger/ledger.json"):
        problems.append("ledger not initialized")
    if problems:
        raise BootError("; ".join(problems))

    ledger = Ledger.load(driver)
    packet = pull(driver, entities)

    return {
        "protocol_version": PROTOCOL_VERSION,
        "contract": BOOT_CONTRACT,
        "session_id": session_id,
        "ledger_rev": ledger.rev,
        "packet": packet,
        "tray": [],  # in-memory SARs awaiting the checkpoint
        "ready": True,
    }
