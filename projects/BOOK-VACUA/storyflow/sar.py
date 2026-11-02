"""Storyflow kernel, part 1: the Story Addition Record (SAR).

A SAR is the atomic unit of cross-session story capture. Sessions only ever
append SARs to their own inbox; the integrator is the sole consumer. This
module validates records and computes identity, and is dependency-free so it
can run in any session or in the integrator without a checkout.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Optional

SAR_KINDS = (
    "event", "character", "rule", "location", "relationship",
    "clue", "visual", "seed", "revision",
)
CONFIDENCE_LEVELS = ("low", "medium", "high")
REQUIRED_FIELDS = (
    "sar_id", "session_id", "base_ledger_rev", "kind",
    "entities", "content",
)


class SALError(ValueError):
    """Raised when a SAR cannot be accepted."""


def new_sar_id() -> str:
    """Time-ordered unique id: sort key and collision-free path in one."""
    return f"{int(time.time() * 1000):013d}-{uuid.uuid4().hex[:8]}"


def normalize_content(content: str) -> str:
    """Collapse whitespace so cosmetic re-wraps do not defeat dedupe."""
    return re.sub(r"\s+", " ", content or "").strip().lower()


def content_hash(content: str) -> str:
    return hashlib.sha256(normalize_content(content).encode("utf-8")).hexdigest()


@dataclass
class SAR:
    sar_id: str
    session_id: str
    base_ledger_rev: str
    kind: str
    entities: list[str]
    content: str
    time_anchor: Optional[Dict[str, Any]] = None
    origin: str = "user"
    user_approved: bool = False
    supersedes: Optional[str] = None
    changes: Optional[Dict[str, Any]] = None
    content_hash: str = ""

    def __post_init__(self) -> None:
        if not self.content_hash:
            self.content_hash = content_hash(self.content)

    # -- validation ---------------------------------------------------------
    def validate(self) -> None:
        if not isinstance(self.sar_id, str) or not self.sar_id:
            raise SALError("sar_id missing")
        if not isinstance(self.session_id, str) or not self.session_id:
            raise SALError("session_id missing")
        if self.kind not in SAR_KINDS:
            raise SALError(f"unknown kind: {self.kind!r}")
        if not isinstance(self.entities, list) or not self.entities:
            raise SALError("at least one entity is required")
        if not isinstance(self.content, str) or not self.content.strip():
            raise SALError("empty content")
        if self.content_hash != content_hash(self.content):
            raise SALError("content_hash does not match content")
        if self.origin not in ("user", "assistant-proposal"):
            raise SALError(f"bad origin: {self.origin!r}")
        if type(self.user_approved) is not bool:
            raise SALError("user_approved must be a boolean")
        if self.user_approved and self.origin != "user":
            raise SALError("assistant proposals cannot grant approval")
        anchor = self.time_anchor
        if anchor is not None:
            if not isinstance(anchor, dict):
                raise SALError("time_anchor must be an object or null")
            if anchor.get("confidence") not in CONFIDENCE_LEVELS:
                raise SALError("time_anchor.confidence must be low|medium|high")
            placed = anchor.get("after") or anchor.get("before") or anchor.get("thread")
            if not placed:
                raise SALError("time_anchor present but carries no placement")
        if self.kind == "revision":
            if not self.supersedes:
                raise SALError("revision SARs must name the entry they supersede")
            if self.changes is None:
                raise SALError("revision SARs must carry a changes object")

    # -- serialization ------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        d = {
            "sar_id": self.sar_id,
            "session_id": self.session_id,
            "base_ledger_rev": self.base_ledger_rev,
            "kind": self.kind,
            "entities": list(self.entities),
            "content": self.content,
            "time_anchor": self.time_anchor,
            "origin": self.origin,
            "user_approved": self.user_approved,
            "supersedes": self.supersedes,
            "changes": self.changes,
            "content_hash": self.content_hash,
        }
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "SAR":
        if type(d) is not dict:
            raise SALError("SAR envelope must be an object")
        approved = d.get("user_approved", False)
        origin = d.get("origin", "assistant-proposal")
        if type(approved) is not bool:
            raise SALError("user_approved must be a boolean")
        if origin not in ("user", "assistant-proposal"):
            raise SALError("invalid origin")
        if approved and origin != "user":
            raise SALError("approval requires explicit user origin")
        if type(d.get("entities")) is not list or any(
            type(entity) is not str or not entity.strip() for entity in d["entities"]
        ):
            raise SALError("entities must be a list of nonempty strings")
        result = cls(
            sar_id=d["sar_id"],
            session_id=d["session_id"],
            base_ledger_rev=d.get("base_ledger_rev", ""),
            kind=d["kind"],
            entities=list(d["entities"]),
            content=d["content"],
            time_anchor=d.get("time_anchor"),
            origin=origin,
            user_approved=approved,
            supersedes=d.get("supersedes"),
            changes=d.get("changes"),
            content_hash=d.get("content_hash", ""),
        )
        result.validate()
        return result

    def inbox_path(self) -> str:
        safe_session = re.sub(r"[^a-zA-Z0-9_.-]", "_", self.session_id)
        return os.path.join("storyflow", "inbox", safe_session, f"{self.sar_id}.json")

    def save(self, driver) -> str:
        """Atomic append to this session's inbox. Re-saving is idempotent."""
        self.validate()
        path = self.inbox_path()
        if driver.exists(path):
            existing = SAR.from_dict(json.loads(driver.read(path)))
            if existing.sar_id == self.sar_id and existing.content_hash == self.content_hash:
                return path  # idempotent re-push: no duplicate created
            raise SALError(f"inbox collision at {path}")
        driver.write_atomic(path, json.dumps(self.to_dict(), indent=2))
        return path


def load_sar(path: str, driver) -> SAR:
    sar = SAR.from_dict(json.loads(driver.read(path)))
    sar.validate()
    return sar
