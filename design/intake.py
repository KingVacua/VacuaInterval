"""Intake classifier. Design fixture. Not a live registry."""

REQUIRED = (
    "intake_id",
    "source_ref",
    "kind",
    "scope",
    "trust_class",
    "relationship",
)


def classify_intake(record):
    if not isinstance(record, dict):
        return {"status": "QUARANTINED", "decision": "deny", "reason": "not_a_record"}
    missing = [key for key in REQUIRED if not record.get(key)]
    if missing:
        return {"status": "QUARANTINED", "decision": "deny", "missing": missing}
    trust = record.get("trust_class")
    if trust in {"untrusted", "quarantined"}:
        return {"status": "QUARANTINED", "decision": "deny", "reason": trust}
    if record.get("relationship") == "contradiction":
        return {"status": "DISPUTED", "decision": "hold", "reason": "contradiction"}
    if record.get("relationship") == "exact_duplicate":
        return {"status": "PROPOSED", "decision": "link", "reason": "duplicate"}
    return {"status": "PROPOSED", "decision": "retain", "reason": "needs_owner_review"}
