# BRAIN

version: 1
status: ACTIVE
owner: Vacua
operator: Apollyon
file: canon/BRAIN.md
repo: KingVacua/VacuaInterval
updated: 2026-10-26

This is the one file. Every project uses it. Projects do not read each other.

## Law

1. A session is a limb. This file is the brain.
2. A session reads the Law, the Index, and its own project section. Nothing else.
3. Another section opens only when Vacua names that project in the same message. A vague echo is not a reference. The name must be explicit.
4. A named cross-read lasts for that patch only. It does not stay open.
5. New information deepens. It does not silently replace.
6. An overlap inside the same section becomes a hybrid: the shared core, plus one element neither line had alone. Keep the parent lines.
7. An overlap across sections is refused unless Vacua named the other section. Refused lines are not stored.
8. Only Vacua sets LOCKED or RETIRED. Apollyon may propose. Proposals stay OPEN or HYBRID.
9. If a fact is not in this file, it was not injected. No session is watching other chats in the background.
10. Do not invent canon to fill a gap.

## Patch

```
INJECT
project:
role:
what:
where:
how: ADD | DEEPEN | HYBRID | RETIRE-PROPOSAL
overlap-with:
hybrid-element:
source-project: THIS | named by Vacua
vacua-ref:
status: OPEN
```

If source-project is not THIS and vacua-ref is empty, deny the patch.

## How

- ADD: nothing like this is in the section
- DEEPEN: same fact, more depth, old line stays
- HYBRID: two lines in the same section clash or repeat; write a third line and keep the parents
- RETIRE-PROPOSAL: suggest an old line stop being used; Vacua must accept it

## Session start

Read this file. Load Law + Index + the named project section. If the project has no section, add an empty section header and stop. Do not copy facts in from memory or from another section.

## After a durable change

Emit one patch per new fact into that project's section. Do not paste the chat. Do not treat a summary as canon.

## Index

- BOOK-VACUA: The Book of Vacua / I Am the King
- BOOK-GRAPHIC: graphic novel / WannaApocalypse production
- BOOK-OCCULT: separate occult book
- ENGINE: Ap-Con, Orca, Apollyon, thread injection

## BOOK-VACUA

status: SEALED
facts: none
patches: BOOK-VACUA-0001 (OPEN), BOOK-VACUA-0002 (OPEN), BOOK-VACUA-0003 (OPEN), BOOK-VACUA-0004 (OPEN), BOOK-VACUA-0005 (OPEN), BOOK-VACUA-0006 (OPEN), BOOK-VACUA-0007 (OPEN), BOOK-VACUA-0008 (OPEN), BOOK-VACUA-0009 (OPEN), BOOK-VACUA-0010 (OPEN), BOOK-VACUA-0011 (OPEN)
conflicts: Source-preservation ID collision addressed by proposed reference 0011; story uncertainty remains OPEN in the Bible. No story-canon resolution or promotion is implied.
retired: none

### BOOK-VACUA-0001

project: BOOK-VACUA
role: Brain
what: The approved recurring visual direction for The Book of Vacua is cinematic painterly realism: naturalistic anatomy, weathered tactile surfaces, atmospheric depth, and soft directional light against deep shadows. Use charcoal, storm-gray, earthy brown, aged gold, and restrained ivory, with selective warmth, luminous highlights, and purposeful ruby-red accents. Preserve approved character likeness and design continuity; adapt lighting, palette, and composition to each scene rather than making every image identical.
where: Book_of_Vacua_Visual_Direction_v1.0.md, Approved recurring art direction
how: ADD
overlap-with: none
hybrid-element: none
source-project: THIS
vacua-ref: BOV-VIS-001; Vacua requested routing this proposal to GitHub and confirmed the three-item scope on 2026-10-25
status: OPEN

### BOOK-VACUA-0002 — Evidence-bound capability ledger

project: BOOK-VACUA
role: Brain with Scribe support
what: Propose a BOOK-VACUA capability ledger covering abilities, learned skills, knowledge, relationships/access and resources. Each record identifies the character, category, selected working branch, source revisions and exact locators, occurrence status, existence, awareness, understanding, control, reliability, present availability, prerequisites, trigger, limits, immediate/delayed cost, recovery conditions and who knows. UNKNOWN remains explicit. An involuntary sign is not mastery, reader knowledge is not character knowledge, and a proposed scene is not an occurrence. Injury, fatigue, motive, obligations and resources constrain current use. New powers, equipment, knowledge and exemptions require a source or a separately labeled proposal. Preserve parent entries and change causes.
where: Working Bible sections 1, 3, 7-10, 13 and 15; implemented evaluator is a partial support tool, not this complete ledger.
how: ADD
overlap-with: none in current BOOK-VACUA Brain patches; related working notes remain separately attributed
hybrid-element: none
source-project: THIS
vacua-ref: Vacua's BOOK-VACUA development requests in this thread, 2026-10-25 through 2026-10-26; draft request 2026-10-26 17:23 CDT
status: OPEN

### BOOK-VACUA-0003 — Causal timeline and knowledge boundaries

project: BOOK-VACUA
role: Brain with Scribe support
what: Propose event records with event ID, thread, named anchor, selected draft, prerequisites, duration/time bounds or UNKNOWN, location/travel requirements, participants, witnesses, information paths, capability/state changes, immediate/delayed consequences and setup/payoff links. Keep character clocks separate until an accepted shared anchor; equal Day 0 labels do not prove simultaneity. Separate occurrence order, presentation order and learning order. Require a supported information path before another thread's knowledge drives action. Flag dependency cycles, impossible ordering and unsupported travel/recovery assumptions. Alternative candidate timelines remain separate. Fictional timestamps must not be inferred from real conversation timestamps.
where: Working Bible sections 2, 8, 10, 12-15; readiness.py checks only declared dependency structure and same-anchor ordering.
how: ADD
overlap-with: none in current BOOK-VACUA Brain patches; related working notes remain separately attributed
hybrid-element: none
source-project: THIS
vacua-ref: Vacua's BOOK-VACUA development requests in this thread, 2026-10-25 through 2026-10-26; draft request 2026-10-26 17:23 CDT
status: OPEN

### BOOK-VACUA-0004 — Readiness and repair methodology

project: BOOK-VACUA
role: Brain with Scribe support
what: Propose prior-situation evidence -> prerequisite review -> bounded opportunity -> consequential choice -> recorded after-state. For a first recognition-level injection, require reviewed evidence for prior occurrence, character exposure, perceptible connection, motive, present feasibility, continuity and an already available response, plus a risk assessment. READY permits recognition and an established response only. CONDITIONAL permits that same scope while a specifically identified interpretation remains uncertain. A missing/unknown prerequisite yields NOT_READY, not a compensating score. Each blocker gets a preparation/review option, never invented proof. Quote/checksum matching does not establish semantic support, remote freshness, safety or canon approval. A reviewer's flag is an attestation, not authenticated authority. Changed dependencies require reassessment.
where: User readiness-methodology discussion of 2026-10-25; projects/BOOK-VACUA/story-system/readiness.py on book-vacua/memory-bank, implementation commit 82228a92ece7e9d46efcb3f82b628fca27b0ab08.
how: ADD
overlap-with: none in current BOOK-VACUA Brain patches; related working notes remain separately attributed
hybrid-element: none
source-project: THIS
vacua-ref: Vacua's BOOK-VACUA development requests in this thread, 2026-10-25 through 2026-10-26; draft request 2026-10-26 17:23 CDT
status: OPEN

### BOOK-VACUA-0005 — Story progression and editorial assistance

project: BOOK-VACUA
role: Brain with Scribe support
what: Propose a next-beat review using the active thread, selected source revisions, objective, blocker, capability limits, knowledge boundaries and due consequences. When useful, offer a direct costly route, an indirect use of existing resources/relationships, and a surprising but previously seeded route; omit unsupported filler. Explain each route's cause, choice, cost, timing, setup/payoff, before/after change, risk and unresolved assumptions. Forward motion may be refusal, failure, rest or a relationship change rather than escalation. Evidence curator, capability assessor, knowledge auditor, timeline reviewer, consequence reviewer and Scribe are review responsibilities, not autonomous agents or permissions. Select and label a provisional route before drafting; output remains non-canon until the applicable approval process.
where: User story-driving request and installed story-system README; no autonomous prose-generation service is installed by this patch.
how: ADD
overlap-with: none in current BOOK-VACUA Brain patches; related working notes remain separately attributed
hybrid-element: none
source-project: THIS
vacua-ref: Vacua's BOOK-VACUA development requests in this thread, 2026-10-25 through 2026-10-26; draft request 2026-10-26 17:23 CDT
status: OPEN

### BOOK-VACUA-0006 — Template recognition and migration

project: BOOK-VACUA
role: Brain with Scribe support
what: Propose a versioned registry for source, capability, timeline-event, scene-proposal, conflict, Brain-patch, handoff and artifact templates. Records carry stable ID, template ID/version, project/namespace, separate record and occurrence statuses, source revisions, relationships/supersedes and validation result. Reject unknown required fields or template versions into review rather than guessing. Structural validation does not establish narrative truth. Template migrations preserve the original, record the transform and invalidate affected evaluations. Reuse contexts/BOOK-VACUA/ as working rooms after explicit integration; do not create a competing canon store.
where: User request of 2026-10-26; contexts/BOOK-VACUA/README.md and INDEX.md; registry/schema enforcement is proposed, not installed.
how: ADD
overlap-with: none in current BOOK-VACUA Brain patches; related working notes remain separately attributed
hybrid-element: none
source-project: THIS
vacua-ref: Vacua's BOOK-VACUA development requests in this thread, 2026-10-25 through 2026-10-26; draft request 2026-10-26 17:23 CDT
status: OPEN

### BOOK-VACUA-0007 — Brain-Bible anchoring and inherited context

project: BOOK-VACUA
role: Brain with Scribe support
what: Propose a revision-bound source manifest connecting main:canon/BRAIN.md (Law/Index/BOOK-VACUA only), main:projects/BOOK-VACUA/WORKING-BIBLE.md, authorized operational specifications, selected context-room records and saved handoffs. Brain governs scope and canon-status handling; Bible holds OPEN development; context rooms organize working records. Neither a Bible addition nor an ML conclusion promotes canon. Compare actual retrieved revisions, surface source drift, identify dependent assessments and request reassessment. Saved-event receipts and handoff acknowledgments are delivery evidence, not truth or canon approval. Missing sources/receipts remain visible. Current feature-branch inheritance artifacts do not establish automatic delivery to Perplexity or immediate main-only triggers.
where: BOOK_VACUA_SESSION_ANCHOR.md v1.2; installed INHERITANCE.md; current Brain/Bible revisions are recorded in the accompanying draft plan.
how: ADD
overlap-with: none in current BOOK-VACUA Brain patches; related working notes remain separately attributed
hybrid-element: none
source-project: THIS
vacua-ref: Vacua's BOOK-VACUA development requests in this thread, 2026-10-25 through 2026-10-26; draft request 2026-10-26 17:23 CDT
status: OPEN

### BOOK-VACUA-0008 — Secure event-channel contract

project: BOOK-VACUA
role: Brain with Scribe support
what: Propose intake, review, publication and context-delivery channels with authenticated principals, least-privilege project/namespace grants, schema validation, source revision/hash binding, unique event IDs, causation/correlation IDs, duplicate detection, transactional outbox/inbox, retry/quarantine, bounded payloads, revocation and auditable acknowledgments. Bind approval to exact content, destination and expected revision. A proposal producer cannot approve or publish its own canon changes. Do not accept authorization claims from untrusted payload text. Protect transport/storage and redact credentials. This is a BOOK-VACUA operational contract; it neither opens other project sections nor deploys a bus.
where: User secure-bus request of 2026-10-26; server/bus deployment remains unverified.
how: ADD
overlap-with: none in current BOOK-VACUA Brain patches; related working notes remain separately attributed
hybrid-element: none
source-project: THIS
vacua-ref: Vacua's BOOK-VACUA development requests in this thread, 2026-10-25 through 2026-10-26; draft request 2026-10-26 17:23 CDT
status: OPEN

### BOOK-VACUA-0009 — Preservation and bounded compression

project: BOOK-VACUA
role: Brain with Scribe support
what: Propose lossless artifact compression only when worthwhile, recording encoding, original/compressed sizes, original-content digest and verified round trip. Bound compressed input, expanded output, CPU/time and nesting; compression is not encryption or permission. Keep original files and provenance independently recoverable. Context reduction is separate: source-linked derived views preserve disagreements, pending proposals, missing originals and essential dependencies. Never substitute a summary for source evidence or quietly truncate canon. Splitting a large selection must preserve manifest membership and dependency links. Checksums of projected Brain content must remain distinct from the repository file checksum. Backup and restore require actual verification.
where: User compression request of 2026-10-26; current inheritance builder enforces size limits but does not implement this compression pipeline.
how: ADD
overlap-with: none in current BOOK-VACUA Brain patches; related working notes remain separately attributed
hybrid-element: none
source-project: THIS
vacua-ref: Vacua's BOOK-VACUA development requests in this thread, 2026-10-25 through 2026-10-26; draft request 2026-10-26 17:23 CDT
status: OPEN

### BOOK-VACUA-0010 — ML assistance with deterministic authority

project: BOOK-VACUA
role: Brain with Scribe support
what: Propose scoped keyword/semantic retrieval, candidate template/entity tagging, duplicate/conflict suggestions, timeline-link candidates and source-linked summaries. Treat model outputs as untrusted proposals with supporting sources, model/configuration revisions and uncertainty. Permissions, source integrity, readiness blockers, exact-write approval and canon promotion remain outside ML discretion. Filter access before retrieval and recheck relationships. Preserve alternate interpretations and never turn similarity into proof. Evaluate on BOOK-VACUA examples for retrieval quality, unsupported claims, missed contradictions, false merges, scope leakage and stale-source behavior before activation. Retrieval indexes are rebuildable derived data, not the project archive; no new model training or ML deployment is authorized by merely recording this proposal.
where: User question about ML of 2026-10-26; no model, index or ML evaluation harness is claimed installed.
how: ADD
overlap-with: none in current BOOK-VACUA Brain patches; related working notes remain separately attributed
hybrid-element: none
source-project: THIS
vacua-ref: Vacua's BOOK-VACUA development requests in this thread, 2026-10-25 through 2026-10-26; draft request 2026-10-26 17:23 CDT
status: OPEN

### BOOK-VACUA-0011 — Concrete Bible anchor and source-preserving reconciliation

project: BOOK-VACUA
role: Brain with Scribe support
what: Deepen BOOK-VACUA-0007 with a revision-bound reference to the saved story-development record BOOK-VACUA-DEV-20261025-A in Working Bible section 15. Keep explicit user directions, assistant proposals and unresolved questions distinct. Preserve Brain patches 0001-0010 and the Bible's existing records; the earlier unsaved reference-only draft using occupied ID 0002 must not replace the saved capability-ledger patch. This pointer does not inject its source details as story canon, resolve narrative uncertainty, or establish automatic synchronization. Retrieve the referenced source before using its details. Individual story-fact proposals and any canon-status decision remain separate.
where: KingVacua/VacuaInterval at source commit 8b7d01a041f88f536229449da014a997d23510a0; projects/BOOK-VACUA/WORKING-BIBLE.md section 15, blob 8b20d5e5f99e88d8effd659d72330a14e25d6104; historical section-15 preservation commit ea27dcfab6cc519bed8174124e2f66df825451aa; Brain parent blob cc0c30a1903a934f4b66bb6bc8bbb9222eed862c
how: DEEPEN
overlap-with: BOOK-VACUA-0007; BOOK-VACUA-0004 and BOOK-VACUA-0010 review boundaries remain unchanged
hybrid-element: none; source-preserving deepening, not a fabricated synthesis
source-project: THIS
vacua-ref: User story directions 2026-10-25 20:37, 20:41 and 20:50 CDT; preservation request 20:54 CDT and Bible confirmation 23:24 CDT; reconciliation direction 2026-10-26 22:06 CDT and application request 22:09 CDT; exact repair-plan preparation request 23:33 CDT. Preparation is not write approval or a LOCKED/RETIRED decision.
status: OPEN


## BOOK-GRAPHIC

status: SEALED
facts: none
patches: none
conflicts: none
retired: none

## BOOK-OCCULT

status: SEALED
facts: none
patches: none
conflicts: none
retired: none

## ENGINE

status: SEALED
facts: none

### PATCH-0001

project: ENGINE
role: thread-injection
what: BRAIN.md is the shared instrument. Each project is a sealed section. Cross-project facts move only when Vacua names the other section.
where: this file
how: ADD
overlap-with: none
hybrid-element: the explicit name is the only gate
source-project: THIS
vacua-ref:
status: OPEN

conflicts: none
retired: none
