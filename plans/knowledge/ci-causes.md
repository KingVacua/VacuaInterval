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

Update 2026-12-14: the step now tests `${NOTION_TOKEN:-}` first and stops with `::error::NOTION_TOKEN is not set. Add the repository secret NOTION_TOKEN.` The job still fails when the secret is missing. A skip was not added.

Rule: a workflow that reads a secret needs a setup check for that secret, so a missing secret shows as a setup gap and not as drift. Do not add a skip.

## 2026-12-14 - secret on the command line (ApollyonCore ci.yml line 83, pre-push-audit check-workflows.yml line 78)

Cause: a token went into the argument list of `curl` (`-H "Authorization: Bearer $RENDER_API_KEY"`, `credential.helper=...$GH_TOKEN`). Every process on the runner, and every debug log that echoes the command, can read an argument list.

Evidence: read-only audit of the two files, 2026-12-14. The token value itself is not in the log; the argument list is.

Fix: the secret reaches the command through the environment only. ApollyonCore writes a curl config on stdin (`printf 'header = "Authorization: Bearer %s"\n' "$RENDER_API_KEY" | curl --config -`). pre-push-audit builds the credential helper from `$GH_TOKEN` inside a shell function.

Rule: a checker fails a workflow when `${{ secrets.` appears inside the text of `run:`, or when a command line carries a secret variable in an argument (`-H`, `-u`, `--password`, `--header` with a `$...TOKEN`, `$...KEY`, `$...SECRET` value). A secret is env-only.

## 2026-12-14 - timeout-minutes on a job that calls a reusable workflow

Cause: `timeout-minutes` is a job key for a job with `steps`. A job with `uses:` has no steps, and GitHub rejects the file, so the whole workflow fails to start.

Evidence: read-only audit of `book-vacua-review-watch.yml`, `book-vacua-security-audit.yml` and `book-vacua-storyflow-tests.yml`, 2026-12-14. The audit rule asked for a timeout on every job; the caller jobs cannot take one.

Fix: no timeout on the `uses:` job. Put the timeout in the called workflow, on its own jobs.

Rule: a checker fails when a job with `uses:` also has `timeout-minutes`, `steps:`, `services:` or `strategy:`.

## 2026-12-14 - cron moved but the schedule guard kept the old minute

Cause: a workflow compares `github.event.schedule` with a fixed string to decide whether to run a scheduled step. A change to the `cron:` line alone leaves the guard false, so the step stops running without a red run.

Evidence: read-only audit of the two automations schedules, 2026-12-14: the `cron:` minute changed and both `github.event.schedule ==` strings still had the old value.

Fix: change the `cron:` line and every `github.event.schedule` literal in the same commit.

Rule: a checker fails when a workflow has both a `schedule:` cron and a `github.event.schedule ==` literal, and the literal minute is not a minute of the cron field.
