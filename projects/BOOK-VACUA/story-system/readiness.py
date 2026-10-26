"""BOOK-VACUA evidence-bound readiness and repair assistance. Standard library only."""
import hashlib
import json
import math
import sys

GATES = ("prior_evidence", "character_exposure", "recognizable_connection", "motive", "present_feasibility", "continuity", "existing_action")
REPAIRS = {
    "prior_evidence": "Locate a selected-draft event, or propose a setup scene; do not backfill an occurrence.",
    "character_exposure": "Identify a witness or established information path; otherwise keep knowledge reader-only.",
    "recognizable_connection": "Identify a perceptible detail; preserve alternative interpretations.",
    "motive": "Connect the response to an established motive, or propose hesitation rather than invent motivation.",
    "present_feasibility": "Check location, time, injury, fatigue and resources; reduce, delay or replace the action.",
    "continuity": "Resolve incompatible premises or preserve explicit alternate working branches.",
    "existing_action": "Use an established response or propose practice/setup; do not grant unexplained control.",
    "sources": "Retrieve authorized source bytes and their current Git blob SHA; rerun after revision changes.",
    "risk": "Explain considered risks and why this response is chosen; do not equate assessment with safety.",
    "timeline": "Resolve dependency errors or contradictory times; retain unknown durations explicitly.",
    "prior_event_status": "Select an established working-draft event, not an unused proposed scene.",
}

def blob_sha(text):
    data = text.encode("utf-8")
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def text(value):
    return isinstance(value, str) and bool(value.strip())


def finite_time(value):
    """Reject booleans and numbers outside the supported finite range.

    This is a technical numeric bound, not a story-time threshold.
    Integer comparisons avoid converting a huge integer to float.
    """
    if type(value) is int:
        return -sys.float_info.max <= value <= sys.float_info.max
    return type(value) is float and math.isfinite(value)

def evaluate(request):
    gaps = []
    warnings = []
    def gap(area, reason):
        gaps.append({"area": area, "reason": reason, "assistance": REPAIRS.get(area, "Correct the input and reassess; do not invent support.")})
    if not isinstance(request, dict):
        gap("input", "Expected a JSON object")
        request = {}
    if request.get("project_id") != "BOOK-VACUA":
        gap("scope", "Only BOOK-VACUA is authorized")
    sources = request.get("sources", {})
    verified = {}
    if not isinstance(sources, dict) or not sources:
        gap("sources", "Selected source snapshots are required")
    else:
        for sid, source in sources.items():
            if not text(sid) or not isinstance(source, dict) or not text(source.get("content")):
                gap("sources", "Malformed source snapshot")
                continue
            content = source["content"]
            if len(content.encode()) > 524288 or blob_sha(content) != source.get("blob_sha"):
                gap("sources", "Source size or Git blob checksum invalid: " + sid)
                continue
            verified[sid] = source
    if request.get("prior_event_status") != "ESTABLISHED_IN_SELECTED_DRAFT":
        gap("prior_event_status", "Occurrence is unselected, unknown or proposed only")
    assessments = request.get("gates", {})
    if not isinstance(assessments, dict): assessments = {}
    for extra in set(assessments) - set(GATES):
        gap("input", "Unknown gate: " + str(extra))
    for name in GATES:
        gate = assessments.get(name)
        if not isinstance(gate, dict):
            gap(name, "Missing assessment")
            continue
        if gate.get("state") != "PASS" or gate.get("reviewed") is not True or not text(gate.get("reason")):
            gap(name, "Requires an explicitly reviewed PASS and a reason")
        refs = gate.get("evidence")
        if not isinstance(refs, list) or not refs:
            gap(name, "Source excerpts required")
            continue
        for ref in refs:
            if not isinstance(ref, dict):
                gap(name, "Invalid excerpt reference")
                continue
            source_id = ref.get("source_id")
            if not text(source_id):
                gap(name, "Evidence source_id must be a nonblank string")
                continue
            source = verified.get(source_id)
            if not source or ref.get("blob_sha") != source["blob_sha"]:
                gap(name, "Excerpt revision is not a verified selected snapshot")
                continue
            start, end, quote = ref.get("start"), ref.get("end"), ref.get("quote")
            if (type(start) is not int or type(end) is not int or not text(quote)
                or not 0 <= start < end <= len(source["content"])
                or source["content"][start:end] != quote):
                gap(name, "Exact excerpt/character offsets do not match")
    risk = request.get("risk", {})
    if not isinstance(risk, dict) or risk.get("reviewed") is not True or not text(risk.get("reason")):
        gap("risk", "Risk assessment is missing or unreviewed")
    events = request.get("timeline", [])
    nodes = {}
    if not isinstance(events, list) or not events:
        gap("timeline", "At least one candidate event is required")
    else:
        for event in events:
            if not isinstance(event, dict) or not text(event.get("id")) or event["id"] in nodes:
                gap("timeline", "Invalid or duplicate event ID")
                continue
            nodes[event["id"]] = event
        indegree = dict.fromkeys(nodes, 0)
        children = {key: [] for key in nodes}
        for eid, event in nodes.items():
            anchor, offset = event.get("anchor"), event.get("offset_hours")
            if not text(anchor): gap("timeline", "Missing named anchor: " + eid)
            if offset is None:
                warnings.append("Unknown time offset: " + eid)
            elif not finite_time(offset):
                gap("timeline", "Invalid time offset: " + eid)
            parents = event.get("after", [])
            if not isinstance(parents, list) or any(not text(p) for p in parents):
                gap("timeline", "Invalid prerequisites: " + eid)
                continue
            for parent in sorted(set(parents)):
                if parent not in nodes:
                    gap("timeline", "Unknown prerequisite: " + parent)
                    continue
                indegree[eid] += 1
                children[parent].append(eid)
                previous = nodes[parent]
                earlier = previous.get("offset_hours")
                if (text(anchor) and previous.get("anchor") == anchor
                    and finite_time(offset) and finite_time(earlier)
                    and offset < earlier):
                    gap("timeline", "Child precedes prerequisite on same anchor: " + eid)
        queue = [n for n, degree in indegree.items() if degree == 0]
        visited = 0
        while queue:
            node = queue.pop(); visited += 1
            for child in children[node]:
                indegree[child] -= 1
                if indegree[child] == 0: queue.append(child)
        if visited != len(nodes): gap("timeline", "Dependency cycle")
    uncertainty = request.get("interpretation_uncertainty")
    if uncertainty is not None and not text(uncertainty): gap("input", "Invalid interpretation uncertainty")
    gaps.sort(key=lambda item: (item["area"], item["reason"], item["assistance"]))
    warnings.sort()
    status = "NOT_READY" if gaps else "CONDITIONAL" if uncertainty else "READY"
    result = {"project_id": "BOOK-VACUA", "status": status, "gaps": gaps,
        "warnings": warnings, "interpretation_uncertainty": uncertainty,
        "selected_revisions": {sid: s["blob_sha"] for sid, s in verified.items()},
        "allowed_scope": "Repair setup only" if gaps else "Recognition and an established response only",
        "canon_approved": False, "story_mutated": False,
        "limits": "Checks structure, exact source bytes and declared dependencies; does not prove semantic truth, safety or remote freshness."}
    result["evaluation_sha256"] = hashlib.sha256(json.dumps(result, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return result

def main():
    if len(sys.argv) != 2: raise SystemExit("Usage: python readiness.py input.json")
    with open(sys.argv[1], "rb") as f: raw = f.read(1048577)
    if len(raw) > 1048576: raise SystemExit("Input exceeds 1 MiB")
    try:
        request = json.loads(raw)
        result = evaluate(request)
    except (ValueError, TypeError, RecursionError) as exc:
        raise SystemExit("Invalid input: " + type(exc).__name__) from None
    print(json.dumps(result, indent=2))
    raise SystemExit(2 if result["status"] == "NOT_READY" else 0)

if __name__ == "__main__": main()
