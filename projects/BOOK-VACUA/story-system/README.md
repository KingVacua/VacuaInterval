# BOOK-VACUA story readiness and gap assistance v1.0

Python 3.10+, standard library only. Scope: readiness/causal-planning library, not the memory-service deployment. This installs the expanded readiness draft without changing canon.

## Run
From this directory:
```
python -m unittest -v test_readiness.py
python -c "import json; from test_readiness import fixture; print(json.dumps(fixture()))" > example.json
python readiness.py example.json
```
Exit 0 = READY/CONDITIONAL; exit 2 = NOT_READY. Invalid input exits nonzero. The example is synthetic, not an assessment of actual characters.

## Workflow
Retrieve authorized source text and its Git blob SHA. Exact text and checksum must match. This is integrity checking, not a digital signature or proof of remote freshness. Assess all seven gates with reasons, reviewed=true and exact source excerpts using character offsets. An unused proposed event is not an established occurrence. Quote matching does not prove semantic support, and reviewer flags are not authenticated identities.

Assess risk and explain the character response; assessment is not a safety guarantee. UNKNOWN prerequisites block readiness. Interpretation uncertainty alone can yield CONDITIONAL. Supply timeline anchors and dependencies. Missing parents, cycles and reversed same-anchor times block readiness. Unknown durations remain explicit; different clocks are not numerically compared. Travel, recovery and information paths still require reviewer assessment.

Each gap returns targeted repair assistance. Setup suggestions remain proposals; rerun against new evidence rather than automatically changing FAIL to PASS. READY permits recognition and an established response only, not new powers or mastery. Prepare next beats with cause, choice, cost, placement, setup/payoff and source references. Preserve the evaluation, source revisions and proposed beat together. External saves require exact-write approval and read-back. This CLI prints JSON and never writes Brain, Bible or remote memory.

## Assistance responsibilities
Evidence curator: find passages without declaring truth. Capability assessor: separate existence, awareness, control and availability. Knowledge auditor: check information paths. Timeline reviewer: check clocks and dependencies. Consequence reviewer: check costs and obligations. Scribe: preserve proposed changes and unresolved gaps. These are review responsibilities, not installed autonomous agents.

## Boundaries
No semantic entailment solver, authenticated reviewer identity, automatic GitHub loader, model call, background engine, session synchronization, original-artifact archive or canon promotion is implemented. Earlier Brain patches remain unwritten unless separately verified. Unit tests do not establish production readiness. Conflicting sources require review, not silent merging.
