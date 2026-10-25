"""Connection admission check. Design fixture. Default deny."""

REQUIRED = (
    "connection_id",
    "purpose",
    "owner_approval_ref",
    "source_identity",
    "destination_identity",
    "direction",
    "least_privilege_scope",
    "policy_enforcement_point",
    "audit_location",
    "expiry_or_review_date",
    "termination_and_revocation_plan",
)


def admit(record):
    if not isinstance(record, dict):
        return {"decision": "DENY", "reason": "not_a_record"}
    missing = [key for key in REQUIRED if not record.get(key)]
    if missing:
        return {"decision": "DENY", "reason": "incomplete", "missing": missing}
    if record.get("status") != "ACCEPTED_DESIGN":
        return {"decision": "DENY", "reason": "not_accepted"}
    if not record.get("acceptance_tests"):
        return {"decision": "DENY", "reason": "no_acceptance_tests"}
    return {"decision": "ELIGIBLE_FOR_REVIEW", "reason": "record_complete_not_deployed"}
