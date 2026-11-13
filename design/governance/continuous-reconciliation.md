# Continuous reconciliation of books and process records

Proposed value: keep accepted knowledge, narrative working material and operational instructions coherent instead of accumulating disconnected additions.

Status: proposed governance policy for review; this file does not install automation or change canon authority.
Source: Vacua's instruction on 2026-11-13 at 02:11 CST that when something new enters, the existing books must be rewritten to create seamless processes.

## Working rule
Treat new material as an intake event. Once accepted for its appropriate working or canonical scope, reconcile the affected existing books and process documents into a coherent current edition. Do not rely solely on append-only addenda when they leave the surrounding text contradictory, duplicated or obsolete.

Rewrite means source-aware integration, not erasing provenance or treating every incoming assertion as true. A raw submission, assistant proposal, accepted working decision and approved canon occurrence are different states. User corrections prevail within their authorized scope. Existing canon-status and exact-write approval requirements remain in force.

## Required reconciliation cycle
1. Capture the new material with source, timestamp, scope, trust state and acceptance status. Unknown or conflicting claims stay marked, not silently resolved.
2. Read the current versions of the named books and records. Map affected sections, terminology, schemas, APIs, workflows, examples, tests and handoffs before proposing edits. Do not invent dependencies or cross-read unnamed projects.
3. Classify each affected item as integrate, supersede, retain as an alternative, dispute or no change. Explain the evidence and preserve unresolved alternatives.
4. Prepare an integrated current edition of affected sections. Update neighboring explanations, indexes, cross-links and implementation instructions where necessary. Prefer targeted coherent rewrites over unnecessary whole-library regeneration.
5. Preserve the prior edition in version history and record source revisions, before/after diff, supersession links, reasons, compatibility implications and unresolved questions. Never delete audit evidence or silently relabel a proposal as canon.
6. Update dependent code, schemas and tests through reviewed programming handoffs when a documentation change affects behavior. A rewritten description does not prove the implementation changed.
7. Validate narrative continuity, operational consistency, links, examples and negative tests appropriate to the change. Recheck approval, resource budget and target revisions before external writes.
8. After approved writes, read back the actual saved state and record which versions are reconciled. Unavailable, stale or deferred destinations remain explicitly pending.

## Existing books
Apply the same review method to existing books, not only future additions. Begin with an inventory and contradiction/dependency report; do not perform blanket destructive rewriting. BOOK-VACUA working material, canon records and operational specifications retain their distinct authority and status. Rewriting one does not automatically authorize edits to another.

A selected working branch may be editorially integrated while its unresolved alternatives remain preserved in the review record. Changing LOCKED/RETIRED or promoting a story occurrence requires the applicable explicit authority; this rule grants neither.

## Programming delivery
Every accepted intake should carry an impact manifest: source revisions, affected books/sections, dependent implementation files, reconciliation decision, acceptance tests, owner, stop conditions and pending approvals. Queue programming changes rather than claiming that documentation has executed them. Changed input or target revisions invalidate stale reconciliation evidence.

## Stop conditions
Hold on source conflict, missing acceptance, ambiguous target, unverified authority, unavailable budget, stale revision or failed validation. Do not guess a seamless narrative or process merely to remove a visible conflict.

## Installation boundary
This commit records the policy on an isolated governance branch. It does not rewrite existing books, merge PR19, alter canon/BRAIN.md, change repository settings, or enable a background rewriting agent. Enforcement, book-by-book reconciliation plans and exact external edits require their own reviewed implementation and approvals.
