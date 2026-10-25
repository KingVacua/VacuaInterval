"""Workflow certainty gate. Design fixture. Not an operations runtime."""

BLOCKING = ("objective", "doing", "acting_on", "creating", "authority_scope", "stop_condition")


def commit_gate(workflow):
    if not isinstance(workflow, dict):
        return {"state": "blocked", "certainty_state": "BLOCKED", "reason": "not_a_workflow"}
    if workflow.get("certainty_state") != "COMPLETE":
        return {"state": "blocked", "certainty_state": "BLOCKED", "reason": "certainty"}
    missing = [key for key in BLOCKING if not workflow.get(key)]
    if missing:
        return {"state": "blocked", "certainty_state": "BLOCKED", "missing": missing}
    return {"state": "committed", "certainty_state": "COMPLETE", "reason": "fields_present"}
