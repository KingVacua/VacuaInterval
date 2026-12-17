# BOOK-VACUA adaptive review freshness gate

Status: local regression-tested candidate; installation and hosted execution must be verified separately. The historical review is saved at d8d29a669df779aaa5c7adbe55af0c7b32a56089. This gate never rewrites the review, Brain, Bible or room records.

## Automatic behavior
On relevant main pushes, PR changes or manual dispatch, read Git tree metadata for the pinned review checkpoint and checked-out commit. Validate the registry, source bindings and exact saved review blob. Discover newly added lowercase Markdown/JSON narrative records, changed/deleted sources and modified review text. Produce review-watch-report.json, a job summary and deterministic finding-task identifiers. New-source task IDs include the new blob revision, so changing an unreviewed addendum does not reuse a stale identity.

Sources: the two explicit canon files, root-level Markdown/JSON in projects/BOOK-VACUA, and narrative records in the declared BOOK-VACUA context rooms. Operational subdirectories are excluded from narrative discovery. Context README/index/map files are excluded to avoid self-induced invalidation. The registered review is checked separately, not used as its own evidence. Other new conflict records trigger coverage review. Binary assets and other branches are outside v1 discovery.

Brain is observed through its full-file blob revision only: no other project prose is loaded into a model or report. A change elsewhere in that shared file may conservatively trigger reassessment; v1 is not a section-projection engine. Metadata collection is not a semantic conflict detector.

## States and gates
- CURRENT_WITHIN_DECLARED_SCOPE: checked revisions unchanged; exit 0, not a canon consistency verdict.
- REASSESSMENT_REQUIRED: a narrative source was added/changed/removed; exit 2.
- BLOCKED_MISSING_SOURCE: a registered dependency is absent; exit 2.
- BLOCKED: invalid registry, inaccessible baseline, tampered/missing review or nonregular source; exit 1.

Findings remain OPEN. Dependency changes mark associated findings for reassessment; core Brain/Bible/policy changes and newly discovered sources invalidate conservatively. No finding becomes RESOLVED through passing tests. V1 accepts only OPEN finding entries and explicitly partial review scope. Closure, replacement review selection, source registration and baseline advancement require a separately reviewed evidence/decision update; do not silently re-baseline to make CI green. Source hash equality is not proof of understanding or authenticated approval.

The existing Hilt addendum was added after c27f8ad3757e9c8b466730507184857b046c3b4b. It should therefore produce REASSESSMENT_REQUIRED on the first real run, rather than a green acceptance result. This is expected drift, not a failed regression test. The old review remains valid as a historical review of its stated checkpoint, not a review of the new addendum. Other known but unregistered files are listed explicitly; the review remains partial because the original Bible read truncated during section 16.3.

## When a registered source changes (the refresh step)
Any byte change to a registered source, including an image link or a caption in an addendum, makes the review stale. The gate reports REASSESSMENT_REQUIRED and the report `plan` block names the new commit and the exact blob revisions.

In the usual case you update two lines in projects/BOOK-VACUA/adaptive/review_watch/registry.json:

- `"source_commit"`: set it to the commit that holds the changed source.
- the changed path inside `"sources"`: set it to the new blob revision of that file.

To print them, run from repository root: python3 projects/BOOK-VACUA/adaptive/review_watch/refresh_registry.py --check. It exits 1 while the registry is stale and names both lines. Then edit the lines by hand, or let the script write them: python3 projects/BOOK-VACUA/adaptive/review_watch/refresh_registry.py --write. The script changes only `source_commit` and the stale `sources` entries. It does not touch `review_blob`, `findings`, `scope_complete`, the review document or any source text. It refuses to write when a registered source was removed, because that needs a reviewer. It also refuses while a new in-scope doc exists. A new doc needs a coverage decision, not a re-baseline: the check prints the exact `"path": "blob"` line to add, and you add that line by hand. A new doc in an in-scope room can no longer land with a green baseline. The check stops with `refresh check could not run: UNEXPECTED_REPO_ROOT` when the script no longer sits four levels under the Git root, so it cannot read another tree by accident.

The check also compares the registered `sources` with the tree at `source_commit`. The baseline is the pair (`source_commit`, `sources`): a manual edit that updates a blob line but leaves `source_commit` old used to pass `--check` while the freshness gate blocked with `BASELINE_SOURCE_MISMATCH` (K-19). Now `--check` fails with the mismatched paths and says not to re-baseline silently; `--write` sets both `source_commit` and the changed source lines to HEAD.

Where the guard runs: .github/workflows/book-vacua-registry-baseline.yml runs the same check on every push that changes a path under projects/BOOK-VACUA, contexts/BOOK-VACUA or canon, on any branch. That filter is wider than the gate scope on purpose: the check itself decides what is in scope, so a doc in a new folder cannot slip past it. BOOK-VACUA coordinated CI calls the same job for pull request and main runs, and you can start it by hand with workflow_dispatch. test_checkout_tree_freshness also prints the same two lines when it fails. A stale registry now fails with the fix in the job log, not only with a gate status.

Run from repository root to print the report plan too: python3 projects/BOOK-VACUA/adaptive/review_watch/review_watch.py --plan. The plan and the refresh are evidence, not approval. A reviewed decision update still advances `source_commit` and the changed `sources` entries.

## Operation and cost
Run from repository root: python3 projects/BOOK-VACUA/adaptive/review_watch/review_watch.py.
Run tests: python3 -m unittest discover -s projects/BOOK-VACUA/adaptive/review_watch -p 'test_*.py' -v.
No external dependencies, model calls, new paid services, scheduled polling, network API calls, workflow dispatches or automatic repository writes. Third-party actions are pinned; token contents access is read-only and checkout credentials are not persisted. Reports contain paths/revisions/status, not source prose or secrets. Artifact retention is 14 days, not a durable reassessment queue. Task identifiers aid deduplication but are not an exactly-once delivery guarantee.

## Limits and acceptance
Review only declared source dependencies; v1 does not infer every semantic dependency or solve the six story decisions. No namespace change or source text can authorize an action. Candidate code can alter its own checks, so configure independently reviewed protected checks before relying on this gate. This workflow is separate from the original adaptive planner; its report is not automatically ingested into Perplexity or subscribed to by the existing run monitor. That integration needs a separate scoped change. No claim of seamless session synchronization or live monitoring is made.

After installation verify exact file hashes, observe the hosted report, confirm the Hilt addition is flagged, exercise a changed/deleted dependency and a modified review, and verify a real approved reassessment is needed before freshness resets. User approval, code/schema status and narrative occurrence remain separate.
