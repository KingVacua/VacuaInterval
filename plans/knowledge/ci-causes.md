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

## 2026-12-14 - a monitor stops the whole run when the token hits the API limit

Cause: a scheduled reader calls the API once per repo and treats HTTP 403 with `X-RateLimit-Remaining: 0` as an ordinary error, so the run ends red and the status file never lands.

Evidence: design review of the uptime heartbeat, 2026-12-14. The heartbeat is built the other way: `LimitReached` stops the loop, the status file is written for the repos already read, the step exits 0 with a `::warning::` line, and the next 15-minute run continues.

Fix: a poller treats the limit as a stop signal, not a failure. It writes what it has, prints one warning, and exits 0.

Rule: a checker fails a scheduled workflow that calls `api.github.com` more than once when its script has no `X-RateLimit-Remaining` check and no clean stop path.

## 2026-12-14 - GitHub switches a schedule off after 60 days without activity

Cause: GitHub disables a `schedule:` trigger when the repository sees no activity for 60 days. A quiet repository therefore stops its own automation without any red run.

Evidence: GitHub documentation for scheduled workflows; the nine scheduled workflows in this account run on 4 of the 18 repos, 2026-12-14.

Fix: a monthly job in `pre-push-audit` appends one dated line to `.github/keepalive.md` in every repo that has a schedule.

Rule: a checker fails when a repo has a `schedule:` trigger and no `keepalive` file, or when the keepalive file has no date line inside the last 45 days.

## 2026-12-14 - two scheduled workflows start in the same 5-minute slot

Cause: crons were chosen one at a time. In `VacuaInterval`, `9,24,39,54` and `7,22,37,52` shared all four slots every hour, so four pairs of jobs always started together.

Evidence: slot analysis of every cron in the 18 repos, 2026-12-14. Twelve of the twelve 5-minute slots in each hour were taken by the three 15-minute workflows, so every other workflow had to land on a taken slot.

Fix: give each workflow its own slot per hour. The governance observer runs every 30 minutes instead of every 15, which frees two slots an hour; the other five workflows moved into the free slots. Runs per day fell from 298 to 254.

Rule: a checker fails when two scheduled workflows in one repo start in the same minute, or when one repo has more than one workflow start in the same 5-minute slot.

## 2026-12-14 - the audit checklist is now tested by the checker (P11 to P19)

Cause: the audit of 2026-12-14 found 172 gaps that no checker rule tested, so the same gap could land again: no `permissions:` block, no `timeout-minutes`, no `concurrency:`, a checkout that keeps the token, a secret on a command line, a guard that does not name its secret, two workflows on one minute, a schedule with no keepalive, and a pin with no release comment.

Evidence: the audit ran as a one-off script and was read by eye. Nothing stopped the next workflow from repeating a finding.

Fix: `pre-push-audit` now holds the rules. `scripts/hardening_rules.py` has P11 to P19 (P11 permissions, P12 timeout, P13 concurrency and cancel-in-progress, P14 persist-credentials, P15 secret in env only, P16 a guard that names the secret, P17 two workflows on one minute, P18 a keepalive for a schedule, P19 a release comment on a pin). `scripts/check_all.py` runs P1 to P19. The nightly checker and the Monday weekly audit both use it, and the weekly audit keeps one issue open while a finding stands.

Rule: a new or changed workflow is not finished until `python3 scripts/check_all.py <repo> --repo-name KingVacua/<repo>` reports 0 findings.

## 2026-12-14 - a test class whose name does not start with `Test` never runs

Cause: `tests/test_progression.py` in `VacuaInterval-RiftWardens` held two plain classes, `TheRule` and `TheRealPlan`, with 18 tests between them. pytest collects a plain class only when its name starts with `Test`, so all 18 were skipped on every run. The suite printed `28 passed` and CI stayed green while 2 of the 18 tests were broken.

Evidence: `pytest tests/test_progression.py --collect-only -q` printed `no tests collected`. Forced with `-o python_classes=The`, 2 of the 18 failed: `test_missing_gate_key_counts_as_always_open` raised `KeyError: 'requires_issue'`, and `test_releasing_never_closes_a_chapter` dropped issue 1 from the released set, a state the game cannot reach.

Fix: rename the classes to `TestRule` and `TestRealPlan`, read the gate key the way `game/progression.gd` reads it (`chapter.get("requires_issue", 0)`), keep the released set growing in the step test, and add `tests/test_collectable.py`, which parses every `tests/test_*.py` and fails with the file name when a class does not start with `Test` or a test name does not start with `test_`.

Rule: a test class whose name does not start with `Test` never runs, so CI can be green while a test is broken. A guard test that walks the test files catches it.
