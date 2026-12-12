# BOOK-VACUA Living-World Kernel

Status: OPEN working tooling; not LOCKED canon. Implements the specification in
`../LIVING-WORLD-AND-DIVINITY-ADDENDUM.md` (sections 2.1-2.6, 3.1-3.3).

## What it does
- Independent presences with goals, limits, knowledge, and comfort (unknown is valid).
- Event eligibility checked BEFORE chance: branch, prerequisites, prohibitions,
  probability basis, divine-authority stage.
- Seeded, deterministic sampling with replay protection. Never reroll for outcome.
- Immediate and delayed (tick-based) state effects.
- Explicit knowledge delivery to named presences only. A fact is world state; an event names who learns it, and no target teaches nobody.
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
`python -m unittest discover -s projects/BOOK-VACUA -p 'test_kernel.py' -v` (31 tests).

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
`test_kernel.py` (31) + `test_pipeline.py` (8) = 39 tests.

## End-to-end encryption (`crypto.py`)
AES-256-GCM with PBKDF2-HMAC-SHA256 key derivation (600k iterations).
The passphrase never leaves the local process. Salt is safe to store.
The payload is deflate-compressed before encryption, so story JSON repeats its
keys but not its bytes: a measured packet frame is 40 percent smaller. A payload
that does not shrink stays raw, and old uncompressed blobs still decrypt.
```python
from world.crypto import new_vault
vault = new_vault("your-passphrase")
enc = vault.encrypt({"chapter": 1})   # base64 string
obj = vault.decrypt(enc)               # original dict
```

## Chapter assistant (`assistant.py`)
One call from brief to encrypted chapter packet:
```python
from world.assistant import quick_chapter
r = quick_chapter("your-passphrase",
                   "Vacua tends the restaurant while Rhoric rests",
                   ["WORKING-BIBLE.md#sec7"])
# r["encrypted_packet"] -> AES-256-GCM encrypted story packet
# r["encrypted_chapter_structure"] -> encrypted chapter outline
# r["encrypted_sar_proposal"] -> encrypted unapproved SAR
```
Auto-detects entities, auto-proposes events from brief keywords, runs the
full pipeline (world boot, presences, sampling, 25-lens review, chapter
structure), advances world time, and encrypts everything.

## Tests
`test_kernel.py` (31) + `test_pipeline.py` (8) + `test_crypto.py` (18) + `test_assistant.py` (11) = 68 tests.

## Art pipeline (`art.py`)
Produces art specs after chapter outlines, all encrypted. The legacy helper
name is retained for compatibility; execution is coupled, not concurrent.
It does not render or inspect images.
```python
from world.art import concurrent_chapter_and_art
r = concurrent_chapter_and_art(passphrase, brief, sources)
# r['chapter'] — encrypted chapter packet
# r['art'] — encrypted art package (designs, scene specs, image prompts)
```
Maintains consistent art style (ART_STYLE) and character designs
(DEFAULT_DESIGNS) across the entire build.

## Tests
68 + 10 art tests. See `test_production.py` for the production-loop suite (30 tests).

## Coverage

CI measures real line coverage of the world package and holds a floor.
See [COVERAGE.md](COVERAGE.md).

## Source-bound chapter, art and Perplexity feedback

Use `world.production` for actual prose/panel packaging, bounded Git source
snapshots, art job readiness, asset inspections, revision dependency tracking,
replay-safe feedback and portable handoff. See [PRODUCTION.md](PRODUCTION.md).
Perplexity performs drafting and image generation through its available tools;
the module does not invent prose or run background sync. Exports remain OPEN,
and plaintext model processing is explicitly distinguished from local encryption.
