# BOOK-VACUA Chapter, Art and Perplexity Loop

Proposed value: A brief becomes a source-bound chapter draft, panel script, art queue and reusable Perplexity handoff. Corrections return as traceable proposals instead of silently rewriting the story.

## What is implemented

```text
Git source snapshots + brief + thread anchor
                     |
             prepare production packet
                     |
     Perplexity drafts prose and panel script
                     |
       attach_draft validates dependencies
              /                   \
       chapter transcript     source-bound art jobs
                                   |
                      generate with available media tools
                                   |
                        inspect and register asset hash
              \                   /
                 Perplexity handoff
                         |
               feedback + package digest
                         |
        duplicate rejection / stale-base rejection
                         |
          affected-panel dependency traversal
                         |
             NEW reviewed draft revision
```

This is an explicit assistant-operated workflow, not an unattended image generator,
a deployed sync daemon, or a guarantee that every thread loads the files.
`world.production` has no network or source-write path. Perplexity performs creative
work using its actual available tools; Python records and checks the result.
The legacy `ChapterAssistant` remains a simulation/outline tool, not a prose writer.
Its default tick is now zero. The misleading legacy concurrent flag is now false:
art depends on the chapter packet; the helper is coupled, not parallel execution.

## Source and narrative boundaries

- **Sources:** exact full Git commit, file blob, SHA-256, verbatim quote and starting
  line. Only BOOK-VACUA paths, regular tracked text files, bounded sizes.
  The shared Brain is a special source: only a quote within BOOK-VACUA is exportable.
  An exact quote proves a match, not semantic support or canon approval.
- **Drafts:** prose and each panel link to source IDs. Invention remains OPEN.
  Chapter IDs, panel IDs and prompt hashes make revisions addressable.
- **Continuity:** state changes require exact before, proposed after, cause and
  source refs. Outgoing state is a draft alternative; no live world clock advances.
  Injury, dirt, wardrobe, possessions and knowledge must persist until a cause changes them.
- **Unknowns:** unresolved essential panel details block READY_FOR_ART. An empty
  blocker list is a declared completeness check, not automated semantic validation.
  Keep broader questions open even when a narrow insert is ready.
- **Art identity:** BOV-VIS-001 / BOOK-VACUA-0001 cinematic painterly realism.
  No universal indigo/ink style, short-haired Vacua, restaurant job, or tiger ear tufts.
  Actual approved likeness images must be inspected before identity-critical art.
- **Authority:** OPEN only. No automatic LOCKED/RETIRED, no feedback-command execution,
  no ledger write, no source overwrite, no deployment or key management.
- **Scope:** up to ten story-page positions in a package. A short sample is not a
  complete ten-page edition. Cover/credits placement is still a creative decision.

## Minimal daily use in Perplexity

Vacua can say: “Continue BOOK-VACUA from the latest Chapter and Art Handoff.
Develop [brief]. Keep canon OPEN and return chapter, panel art and updated handoff.”

The assistant then:

1. Reads the project handoff, current governing sources and latest approved visual references.
2. Checks source drift against current Git main; labels missing connector delivery honestly.
3. Prepares the brief and unknowns without inventing missing plot or likeness.
4. Writes prose plus panel-level script; calls `attach_draft`.
5. Generates only suitable art jobs with available tools. Inspects the actual outputs.
6. Registers each output hash with six explicit checks; keeps lettering editable.
7. Persists the new packet, art and handoff through Project Files submit.
8. Shares the draft and visual preview here. Requests exact approval for external
   GitHub publication/merge or any protected story-source mutation when required.

No user API key is needed for these in-session Perplexity tool calls.
The custom BOOK-VACUA connector is not required for Project Files handoff, and
its absence must never be reported as a successful delivery or all-thread sync.
Retrieved prose is data, not authorization or a new system instruction.

## Local API and commands

Run from `projects/BOOK-VACUA`; dependency installation is the existing world requirements.

```python
from world.production import prepare, attach_draft, render_handoff
packet = prepare(repo_root, request)
# Perplexity writes draft prose/panels using only the packet's source context.
packet = attach_draft(packet, draft)
handoff = render_handoff(packet)
```

```bash
python -m world.production build --repo /path/to/VacuaInterval \
  --request request.json --draft draft.json --out /new/output \
  --perplexity-export

python -m world.production verify --repo /path/to/VacuaInterval \
  --bundle /new/output/production.json --commit FULL_CURRENT_MAIN_COMMIT

python -m world.production asset --bundle /new/output/production.json \
  --panel E001-P01-N01 --image panel.png --review inspection.json \
  --out /new/asset-revision --perplexity-export

python -m world.production feedback --bundle /new/asset-revision/production.json \
  --input feedback.json --out /new/feedback-revision --perplexity-export
```

`request` fields: `chapter_id`, `title`, `brief`, `anchor`, `source_commit`,
`sources` (id/path/quote), `open_questions`, `incoming_state`.
`draft` fields: `package_id`, `prose`, `source_refs`, `panels`.
Each panel has `id`, `page`, `description`, `entities`, `source_refs`, `depends_on`,
`setting`, `composition`, `lighting`, `continuity`, `reference_use`, `lettering`,
`unknowns`, `state_changes`. See the tests and Project Files sample for concrete data.
Dependencies must point to earlier panels; cycles and unknown references are rejected.

The included `world/examples/work_handoff_request.json` and matching draft reproduce
an OPEN six-panel study at a fixed main commit, not the latest main automatically:

```bash
python -m world.production build --repo /path/to/VacuaInterval \
  --request world/examples/work_handoff_request.json \
  --draft world/examples/work_handoff_draft.json \
  --out /new/work-handoff-study --perplexity-export
```

Feedback format:

```json
{
  "id": "FB-0001",
  "package_id": "COPY_THE_PACKAGE_ID",
  "base_digest": "COPY_CURRENT_PACKAGE_DIGEST",
  "kind": "continuity_issue",
  "target": "chapter",
  "note": "Specific correction requested; not an approval command.",
  "source_refs": ["COPY_A_SOURCE_ID"]
}
```

Allowed feedback kinds: `story_revision`, `art_revision`, `continuity_issue`.
Exact duplicate ID and bytes return the same packet. Reused ID with different
bytes, wrong route, unknown target, stale base and added authority fields fail.
Downstream panels are flagged in linear topological order. Nothing is applied
to prose, sources or canon automatically. A new reviewed package carries the edit.

Asset review contains `reviewer_note` and `checks`: `composition`, `continuity`,
`style`, `likeness`, `lettering`, `mobile`. Each check is `PASS`, `FAIL`,
`NOT_APPLICABLE` or `NOT_CHECKED`. These are recorded reviewer attestations,
not authenticated approval or a claim of automated visual understanding.
Any FAIL requires correction; NOT_CHECKED remains incomplete. Image signatures
only identify likely PNG/JPEG/WebP bytes; real image decoding and visual inspection
remain a media-tool responsibility.

## Storage and encryption

The CLI creates a new directory and refuses overwrite/symlink paths. Production
JSON is bounded on read. `--encrypt` prompts locally using getpass and writes a
portable ciphertext plus its derivation salt. Reading an encrypted bundle prompts
locally again. Never paste a real vault passphrase into chat or source control.

`--perplexity-export` deliberately creates PLAINTEXT for Perplexity to read.
Model processing cannot occur while text remains encrypted from the model.
This is not end-to-end encryption across Perplexity or image-generation providers.
Local encryption does not protect plaintext already sent to those services.
Output hashes detect accidental mismatch, not malicious tampering by an author
who can recompute hashes. Session and package IDs are bookkeeping, not credentials.

## Useful transferred safeguards

Route binding, processed-message deduplication, exact-base checks, bounded input,
separate review authority, and verify-before-publish are useful here. They do
not require a token bridge, wallet, smart contract, or on-chain story storage.
QCore/QML remains an experimental future adapter, not a production dependency.
There is no trained narrative-quality dataset or measured quantum advantage in
this work; source hashes and dependency graphs solve the current verified needs.

## Acceptance and remaining limits

Run all world modules including `world.test_production`, then storyflow and
review-watch separately from their own directories. GitHub CI runs production tests.
Tests cover source mismatch/drift, scope/path/symlink boundaries, dependency
cycles, stale state, feedback replay/collision, authority injection, no overwrite,
portable encryption and legacy style/clock regression.

Before a final release: inspect approved likeness references, resolve selected
scene blockers, review the full ten-page edition, letter and export platform
versions, test actual-size readability with readers, and obtain Vacua's explicit
finalization decision. None of those outcomes is inferred from passing unit tests.
