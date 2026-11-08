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
