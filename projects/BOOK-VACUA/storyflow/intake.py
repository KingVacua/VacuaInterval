"""Untrusted BOOK-VACUA intake validation; no persistence or canon authority.

Not wired to HTTP or the integrator. A future authenticated adapter must call
this boundary before SAR parsing. Claimed approval is rejected, never trusted.
"""
import copy
import re

class IntakeError(ValueError):
    pass

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}\Z")
_FIELDS = {"sar_id", "session_id", "base_ledger_rev", "kind", "entities",
           "content", "time_anchor", "origin", "user_approved", "supersedes",
           "changes", "content_hash"}
_KINDS = {"event", "character", "rule", "location", "relationship", "clue",
          "visual", "seed", "revision"}

def prepare_proposal(payload):
    """Return a detached, non-approved SAR mapping or fail closed.

    Caller must enforce authentication, body-size limits, provenance, and durable
    idempotency separately. This function does not authorize storage or execution.
    """
    if type(payload) is not dict or set(payload) - _FIELDS:
        raise IntakeError("invalid envelope")
    for key in ("sar_id", "session_id"):
        value = payload.get(key)
        if type(value) is not str or not _ID.fullmatch(value):
            raise IntakeError("invalid " + key)
    if type(payload.get("user_approved", False)) is not bool:
        raise IntakeError("approval must be a boolean")
    if payload.get("user_approved", False):
        raise IntakeError("external intake cannot grant approval")
    if payload.get("origin") != "assistant-proposal":
        raise IntakeError("external intake must be an explicit proposal")
    if type(payload.get("kind")) is not str or payload["kind"] not in _KINDS:
        raise IntakeError("invalid kind")
    content = payload.get("content")
    if type(content) is not str or not content.strip() or len(content.encode("utf-8")) > 65536:
        raise IntakeError("invalid content")
    entities = payload.get("entities")
    if type(entities) is not list or not 1 <= len(entities) <= 64:
        raise IntakeError("invalid entities")
    if any(type(e) is not str or not e.strip() or len(e) > 256 for e in entities):
        raise IntakeError("invalid entity")
    if type(payload.get("base_ledger_rev")) is not str or not payload["base_ledger_rev"].strip():
        raise IntakeError("base ledger revision required")
    result = copy.deepcopy(payload)
    result["origin"] = "assistant-proposal"
    result["user_approved"] = False
    return result
