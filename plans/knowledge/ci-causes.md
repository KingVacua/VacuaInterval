# CI causes

One entry per live break. Each entry names the cause, the evidence from the log, and the rule that stops it coming back.

## 2026-12-14 - BOOK-VACUA ecosystem lint (run 49245886175, commit 4083057)

Cause: `hosted-gate-tests.yml` arrived without a `concurrency:` block and without an entry in `ecosystem/registry.json`. The registry mode is `enforce`, so both findings exit 1.

Evidence: `UNREGISTERED:1;NO_CONCURRENCY:1;WORKFLOWS:39`, then `UNREGISTERED hosted-gate-tests.yml`, then `NO_CONCURRENCY hosted-gate-tests.yml`, then `Process completed with exit code 1`.

Fix: add the concurrency block to the workflow, and register the workflow in `ecosystem/registry.json`.

Rule: a new or changed workflow is not finished until `python3 ecosystem/lint_workflows.py` reports no findings and the file is in `ecosystem/registry.json`.

## 2026-12-14 - BOOK-VACUA state drift (run 49245886214, commit 4083057) - blocked

Cause: the repository has no `NOTION_TOKEN` secret. The step gets an empty value, and `bridge/tools/state_drift.py` stops with exit code 2.

Evidence: the step env shows `NOTION_TOKEN: ` with no value, then `NOTION_TOKEN is not set. This check reads the Notion page, so it cannot run.`, then `Process completed with exit code 2`. The message comes from `bridge/tools/state_drift.py`, and no other file reads a Notion token.

Status: blocked on the owner. The check compares the file with a live Notion page. Without the secret it cannot pass, and a skip would weaken the check.

Rule: a workflow that reads a secret needs a setup check for that secret, so a missing secret shows as a setup gap and not as drift. Do not add a skip.
