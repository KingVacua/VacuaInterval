# Storyflow revision-preservation contract

Project: BOOK-VACUA
Engineering regression standard: 2026-11-04
Scope: Storyflow revision containment and its tests; no canon or publication approval.

## Current contract

The public resolver preserves revisions as separate variants of their original target. A LOCKED target produces LOCKED_VARIANT; other existing target states produce VARIANT. These are resolver actions, not a new ledger status. A user_approved boolean is validated input, not authenticated promotion authority. Automatic fast-forward and merge remain disabled until a separately reviewed approval and base-revision mechanism exists.

For conflicting and disjoint proposals:
- Preserve the complete original entry, including status, text, metadata and provenance.
- Retain each proposal separately with its content, changes, target, approval flag and provenance.
- Never create a replacement CANON entry merely because a revision carries user_approved=True.
- Preserve protected LOCKED, RETIRED and SUPERSEDED entries. LOCKED attempts also require a notice.
- Persist accepted variants and processed identities; a retry must not duplicate variants, mutate the ledger or advance its revision.

## Required regression coverage

Keep the legacy Rule 6 and Rule 7 test identifiers for continuity, but assert the current public contract rather than disabled private candidate branches. Never bypass public classify/apply guards to make an old test green.

The Rule 7 clash test runs 40 isolated subcases: five target statuses, four pairs of boolean approval flags and both proposal arrival orders. Deterministic SAR identifiers and a fresh temporary filesystem per subcase prevent cross-case state leakage. The disjoint-change test exercises the same preservation assertions. Both reload persisted ledger data and check no-op retries. Existing missing-target, forged-decision, direct-ledger and defensive-copy tests remain required companions.

## Build-to-last change standard

When authority, persistence or revision semantics change, inspect affected callers, transport integration, legacy expectations and boundary tests together. Record the intended contract, preserve working safeguards, add regression coverage for the failure family, and obtain exact approval for external writes. Do not silently skip tests, add expected-failure markers, suppress evidence or re-enable an unsafe path just to clear CI.

Run the full coordinated CI suite before merge or deployment. A targeted local pass is not a full-suite pass; a saved commit is not a deployed fix. Retain the actual failed evidence and verify saved content independently. If a future test requires promotion or merging, first establish the separately reviewed authority mechanism and update this contract and its tests in the same approved change.

This standard is a regression boundary, not a guarantee against all future defects, authenticated approval provenance, filesystem concurrency safety or production readiness. Do not infer any of those from green tests.
