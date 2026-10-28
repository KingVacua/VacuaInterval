# BOOK-VACUA round-trip validator draft

Not installed and no real round trip executed. No network calls, GitHub writes, automatic receipt completion, canon promotion or embedded instruction execution. Standard-library Python; Git is used only to read claimed payload revisions from a local checkout. Full commit history is requested by the proposed CI workflow, but missing/unreachable evidence commits still block validation.

## Scope
This is an explicit field/type/enum validator for the proposed v1 JSON records, not a JSON Schema engine. All object keys are closed and required by the code. The previously unspecified verification.checks entry shape is now: {"check_id":"transport_integrity","state":"PASS","evidence_references":["actual-retained-evidence-locator"]}. Check IDs are transport_integrity, provenance, authority, occurrence, knowledge_boundary, uncertainty, instruction_isolation, freshness and failure_honesty. A reference string is not authentication of the referenced evidence.

## Commands, from repository root
python3 -m unittest discover -s projects/BOOK-VACUA/integration-tests/round-trip-tools -p 'test_*.py' -v
python3 projects/BOOK-VACUA/integration-tests/round-trip-tools/validate_round_trip.py --mode structure
python3 projects/BOOK-VACUA/integration-tests/round-trip-tools/validate_round_trip.py --mode acceptance

Structure mode exits 0 for consistent records, including correctly unexecuted templates. This does NOT mean the round trip passed. Invalid records exit 1. Acceptance mode exits 2 after structurally valid records because an independent approval/session/tool-evidence verifier is not yet integrated. The code deliberately has no bypass flag that turns receipt assertions into trusted evidence. It also cannot infer from a Git hash that a second Perplexity session read or understood a file.

Checks: 1 MiB bounded file reads; duplicate/nonfinite JSON rejection; no symlink records; project/test/revision/path identity; synthetic/non-canon authority; enum/type/hash/timezone rules; premature evidence and incomplete PASS rejection; byte-level SHA-256 comparisons; local Git payload/40-character SHA-1 blob consistency for claimed completed saves/retrievals; closed interpretation fields. Payload checksums cover exact raw file bytes, without reformatting JSON. UPDATE records require a previous blob identifier, but this does not independently prove a compare-and-swap write or authorization occurred.

Limitations: This is a synthetic fixture contract, not a general story-record validator. The fixture author remains ASSISTANT, even after transport approval. Location is unspecified in this canary. Freshness across changing main, revision-two change policy, external tool evidence authenticity, receiver identity, actual historical write protection, injection resistance of a live LLM, and unavailable-source behavior require an independent end-to-end verifier. Existing claims of PASS in a receipt are checked for consistency but never promoted to a verified acceptance result. Current scanner expects one current payload/write/retrieval bundle per test ID; historical receipt versions can remain in Git history or need a separately specified archive layout. No protocol schema change is silently inferred.

The proposed workflow uses read-only contents access, no credentials persisted in checkout, no PR-target workflow, no deployment or live API operations. Pinned actions do not prevent a repository writer from changing the validator; independent review and protected required checks remain necessary. Reports expose validation codes/statuses, not the payload text. No Actions hosted run is claimed.
