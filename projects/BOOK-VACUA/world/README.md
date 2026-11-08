# BOOK-VACUA Living-World Kernel

Status: OPEN working tooling; not LOCKED canon. Implements the specification in
`../LIVING-WORLD-AND-DIVINITY-ADDENDUM.md` (sections 2.1-2.6, 3.1-3.3).

## What it does
- Independent presences with goals, limits, knowledge, and comfort (unknown is valid).
- Event eligibility checked BEFORE chance: branch, prerequisites, prohibitions,
  probability basis, divine-authority stage.
- Seeded, deterministic sampling with replay protection. Never reroll for outcome.
- Immediate and delayed (tick-based) state effects.
- Explicit knowledge delivery to presences.
- Feasible-option filtering that preserves motives and limits.
- Divine authority checked by stage, controlled law, and jurisdiction.
- 25 disciplinary field-review adapters (presence of fields, not semantic validity).

## What it does NOT do
- Authenticate inputs or promote canon.
- Calibrate probabilities; every numeric value carries a basis label and unknown blocks.
- Simulate biology or guarantee scientific validity.
- Call external services or persist state across sessions.

## Usage
```python
from world.operations import boot_world, register_presence, propose_event, sample, advance
w = boot_world(branch="main", anchor="A1")
register_presence(w, id="vacua", kind="person", limits=["cannot_fight"])
e = propose_event(w, event_id="ev1", kind="encounter", description="...",
                  probability={"value": 0.5, "basis": "fiction-calibrated", "interval": "per-day"})
print(sample(w, e, seed=42))
```

## Tests
`python -m unittest discover -s projects/BOOK-VACUA -p 'test_kernel.py' -v` (21 tests).

## Holistic pipeline (`pipeline.py`)
Connects the kernel to the storyflow SAR system:
```python
from world.pipeline import holistic_run
result = holistic_run(brief="...", sources=["WORKING-BIBLE.md#sec7"],
                       presences=[{"id": "vacua", "kind": "person", "limits": ["cannot_fight"]}],
                       events=[{"event_id": "ev1", "kind": "quiet", "description": "...",
                                 "probability": {"value": 0.7, "basis": "fiction-calibrated",
                                                  "interval": "per-day"}}],
                       seed=42)
# result["packet"] -> OPEN story packet with world snapshot
# result["sar_proposal"] -> unapproved SAR proposal for storyflow
```
Stages: brief validation -> world boot -> presences -> event proposal -> review/sampling
-> 25-lens interdisciplinary review -> story packet -> SAR proposal (never auto-approved).

## Tests
`test_kernel.py` (21) + `test_pipeline.py` (7) = 28 tests.
