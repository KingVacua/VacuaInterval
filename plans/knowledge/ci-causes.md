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

## 2026-12-16 - stale self-check template copies failed the canonical comparison (K-11) - pre-push-audit, Orca, VacuaInterval, automations

Cause (K-11): P22 now compares every repository's `.github/self-check/self_check.py` with the canonical `scripts/self_check.py` in this repository, and P22 also checks that each repository's `.github/workflows/self-check.yml` equals the workflow rendered from that template. Three repositories held copies that were older than the canonical file: the Orca copy was 30010 bytes, and the VacuaInterval and automations copies were 29630 bytes, against 29691 bytes for the canonical file. The difference was only in comments, except that Orca's copy and workflow still had an extra `push:` trigger and the matching `if:` condition. A copy of the canonical file alone would not have passed the render check either, because the committed `self-check.yml` files came from the older template. The nightly workflow checker therefore failed on main with three P22 findings.

Evidence: run 49691754159 (workflow `workflow checker`, job `check`, step `Check every repository`), commit 02cf1b17. The step reported stale copies of the template in `KingVacua/Orca/.github/self-check/self_check.py`, `KingVacua/VacuaInterval/.github/self-check/self_check.py` and `KingVacua/automations/.github/self-check/self_check.py`. Both the canonical file and the three copies define `workflow_text(cron, keepalive_cron)` and `NotFound`, so the canonical file did not change shape in a way that an old copy could never match; a byte diff showed the real differences in comments and (in Orca) the extra trigger. The known causes K-1 to K-10 do not fit this break: this was not a missing secret, a push race, or another workflow failure, and no repo-name line was in the diff, so ignoring a line would have weakened P22.

Fix: in each of the three repositories, the canonical `scripts/self_check.py` was copied verbatim over `.github/self-check/self_check.py`, and `.github/workflows/self-check.yml` was re-rendered from the canonical template with the two cron lines that repository already used (Orca: `9-54/15 * * * *` and `7 4 1 * *`; VacuaInterval and automations: `9,24,39,54 * * * *` and `8 4 1 * *`). The canonical file was not changed. One PR per repository (Orca #27, VacuaInterval #73, automations #19) was opened, passed every check, and was merged. With the copies in line, P22 reported 0 findings and the next workflow checker run on main passed.

Rule (K-11): when the canonical `scripts/self_check.py` changes, copy it to every repository's `.github/self-check/self_check.py` and re-render every `.github/workflows/self-check.yml` from the new canonical template in the same change, keeping each repository's own cron lines. Never edit the canonical file to match an old copy, and never weaken the comparison to hide a stale copy.

## 2026-12-17 - registry baseline check could pass while the freshness gate blocked (K-19) - VacuaInterval

Cause (K-19): `refresh_registry.py --check` compared only the registered `sources` blobs with the in-scope tree at `HEAD`. It did not check that the tree at `source_commit` matched those same blobs. A manual edit that changed a source blob line but left `source_commit` old made `--check` print `registry baseline is current` and exit 0, while `review_watch.py` read the old tree at `source_commit` and stopped with `BASELINE_SOURCE_MISMATCH`. The check compared against `HEAD` only, not the baseline pair (`source_commit`, `sources`).

Evidence: local reproduction on commit `e2ffbd0` with the `test_refresh_registry.py` layout: changed `projects/BOOK-VACUA/NOTE.md`, committed, updated only `sources[NOTE]` and committed again. `refresh_registry.py --check` exited 0 with `registry baseline is current`, while `review_watch.py` exited 1 with `{"status": "BLOCKED"}` and `review-watch-report.json` error `BASELINE_SOURCE_MISMATCH`. Other possible causes ruled out: (1) the baseline check is wired into PR and main runs through `book-vacua-review-watch.yml` and `book-vacua-storyflow-tests.yml`; (2) `hint()` already accepts a dict or a list of new paths after `b3c2ef0`; (3) `refresh_registry.py --check` already fails on a new in-scope source (test `test_new_in_scope_source_fails_and_write_refuses`).

Fix: `refresh_registry.py --check` now also compares the registered `sources` with the in-scope tree at `source_commit`. A mismatch fails with the exact paths and tells the reader to set `source_commit` to the commit that holds the registered blobs or run `--write` (which sets both `source_commit` and changed `sources` to `HEAD`). The failure names K-19 and says not to re-baseline silently. Added tests in `test_refresh_registry.py` for the stale `source_commit` case and the `--write` repair.

Rule (K-19): the baseline is the pair (`source_commit`, `sources`), not just `sources` at `HEAD`. After changing an in-scope source, run `python3 projects/BOOK-VACUA/adaptive/review_watch/refresh_registry.py --check` (or `--write` for changed lines) and `python3 -m unittest discover -s projects/BOOK-VACUA/adaptive/review_watch -p 'test_review_watch_integration.py'` before pushing. Register every new in-scope source in `registry.json` in the same commit, and keep `hint()` compatible with both a dict and a list of new paths.

## 2026-12-19 - ordinary code change starts no test job (K-20) - my-device, vacua-inbox, automations, apollyon-core

Cause (K-20): the CI triggers or jobs did not connect real code to a test. `my-device` and `vacua-inbox` ran `workflow-check.yml` only for `.github/workflows/**`, and their `validate.yml` covered only the data folders and one validator script; a change to `scripts/check_workflows.py`, `hooks/pre-push-audit.sh`, `install.sh` or `tests/` started no job that ran the checker or the tests. `automations` had no test workflow at all: a `jobs/*.mjs` change started only the `events` router and the self-check template render, not `npm test`. `apollyon-core` ran its `check` job on every push, but that job checked only `keepalive.md` and `dependabot.yml`; a change to `hooks/pre-push-audit.sh` was not tested.

Evidence: audit of all 18 KingVacua repositories on 2026-12-19, checked against GitHub workflow runs. `my-device`: 4 of the last 10 default-branch commits started a workflow run (merge commits `006a03b` and `cebebde`, plus `ec6374c` and `f133cb1`); commits changing only scripts, hooks, installer or tests started none. `vacua-inbox`: 4 of the last 10 started a run (merge commits `4c5f3ff` and `4e73f7f`, plus `ab3616f` and `7425ec8`); the same gap. `automations`: 5 of the last 10 started push or pull-request runs (`events` and `self-check template`), 4 more had only scheduled or manual runs on that HEAD, and 1 had none; none ran `npm test`. `apollyon-core`: its only default-branch commit started the `ci` run, whose `check` job did not execute or syntax-check the hook. StepOne had the same hole and was fixed in PR #15 (K-14).

Fix: `my-device` PR #15 (merge `e5c35be861369b762b0b367963f4e6edcd9c8489`), `vacua-inbox` PR #15 (merge `7a8817245524c07a4996f4b123e68552ab1521da`), `automations` PR #35 (merge `2eb91cc9e55aeacfecdcd238c220766e73e6f0e2`) and `apollyon-core` PR #6 (merge `facac3b0cd27bfc6542489b366706b36ab7889c1`) now start a job on `push` to `main` and on `pull_request` for the real source, script, hook, installer, test, workflow and checked-data paths, and run the repository checker and test suite (or, in the placeholder `apollyon-core`, a cheap `bash -n` hook syntax check). Each fixed repo also has a guard test or check that fails when the triggers, job settings or commands go missing. All four PR runs and all four newest `main` runs are green.

Rule (K-20): every repository with code must have a workflow that runs on `push` to `main` and on `pull_request`, with a path filter that includes every script, source, hook, installer, test, workflow and checked-data path, and a job that runs the repository's own checker and test suite (or a cheap syntax or parse check when no suite exists). Add a small test that fails when those triggers, commands or pinned actions go missing. A workflow that checks only `.github/workflows/**`, or a job that runs something other than the tests, does not cover an ordinary code change.

## 2026-12-19 - syntax-only CI hid a working hook and missed a CRLF conflict marker (K-21) - apollyon-core

Cause (K-21): the repository called itself an empty placeholder, but `hooks/pre-push-audit.sh` v1.1.0 is working code copied from the VacuaInterval hook family. CI ran only `bash -n` and checked the README, keepalive and Dependabot files, so it proved syntax only and never ran the hook. Two defects stayed hidden. First, the conflict-marker regex `^=======$` did not match a bare `=======` line with a CRLF line ending (`=======\r\n`), so a file containing that separator got `merge conflicts — no unmerged paths or markers` and `PUSH ALLOWED`. Second, the README said “This repository holds a README and a license, nothing else” and “There is no code here yet” while the hook was tracked and working. K-20 connected the trigger paths, but it accepted the placeholder's syntax-only `check` job; a syntax check is not behaviour coverage.

Evidence: local reproduction in a temporary repository before the fix. `test_crlf_conflict_separator_blocks_push` ran `hooks/pre-push-audit.sh --check` on a tracked file containing only `=======\r\n` and got exit 0 and `PUSH ALLOWED`; after the regex fix it got exit 1 and `PUSH BLOCKED`. `test_readme_names_real_hook_and_does_not_claim_empty_repo` failed on the old README and passed after the update. The new suite has 55 standard-library tests: 51 run the real hook in temporary Git repositories (CLI and config safety, conflicts, working tree, divergence, linters, test runners, Godot checks, audit log and refusals) and 4 guard the CI workflow and README.

Fix: `apollyon-core` PR #8 (merge `4da4647b851df461fc5677ee88c53259031117cf`) adds `tests/test_pre_push_audit.py` and `tests/test_repo_checks.py`, fixes the marker regex to `^=======[[:space:]]*$`, updates the README to describe the hook and tests, and adds a dedicated `Run the test suite` step to `ci.yml` with a guard test that fails when the step goes missing. The PR run `50503906555` and newest main run `50504008630` are green. The six-gate hook and its timeout limits were not changed.

Rule (K-21): a syntax check (`bash -n`, compile or parse) is not a behaviour test. Every script or hook that a repository tracks must have CI tests that run its normal path, bad-input and refusal paths, and boundary inputs (including empty values and CRLF line endings). Keep README claims aligned with the files present, and test the CI step and README claim so they cannot silently drift. A copied hook is real code, not placeholder content, so do not let a “placeholder” label skip behavioural tests for working code.

## 2026-12-19 - scheduler mechanics untested while job bodies had tests (K-22) - automations

Cause (K-22): `automations` CI ran `npm test` for the job scripts, but nothing tested the scheduler's own guarantees. Overlap, missed ticks, DST, bad job data, hostile names, state writes and failure isolation had no behaviour tests, so defects stayed hidden: the DST fall-back window missed the first repeated hour, a full-disk write raised a raw traceback, the heal step accepted unknown state fields and corrupt state with exit 0, duplicate-cron workflows were still dispatched, unsupported schedule time zones and unknown schedule fields were accepted, missing or non-executable scripts were not refused, hostile workflow names were not redacted, and one failed rerun or dispatch stopped later jobs.

Evidence: local reproduction before the fix. The new 24 Python tests run the real `.github/self-check/self_check.py` and `heal_missed_schedules.py`; on the unfixed scripts they gave 25 failures and 5 errors, and after the fix all 24 pass. Four Node tests guard the workflow concurrency blocks, catch-up rules, unchanged Jermont schedules and script existence. `npm test` now runs both suites: 45 Node tests and 24 Python tests, all green. The existing CI job `test` and its `npm test` step stayed unchanged.

Fix: `automations` PR #37 (merge `a905c2a03dfb62b33faec862dfb4e572f047c253`) adds `tests/test_scheduler.py` (24 standard-library tests) and `tests/scheduler.test.mjs` (4 guard tests), and fixes the scheduler and heal scripts with the smallest change: a shared state lock, DST-correct window, strict state shape, plain `Error:` lines for bad state and write failures, time zone and schedule refusal, duplicate-cron skip, name redaction and per-job failure isolation. The PR runs `50507666957`, `50507666891` and `50507667004`, and the newest main runs `50507748199`, `50507748161` and `50507748144` at the merge commit are green. No schedule, workflow file, hook, gate or job action changed.

Rule (K-22): test the scheduler's mechanics before adding more tests for job bodies. Run two writers on one state file, skip a tick and check catch-up once, cross a DST fold, leap day and month end, feed missing and unknown fields, a bad cron, missing or non-executable scripts, hostile names, corrupt and full-disk state, and a failing, hanging or error-printing job. Keep a guard test that fails when the overlap or catch-up rules are removed, and leave every schedule that Jermont set unchanged until he approves a change.

## 2026-12-19 - unattended drift watch trusted upstream files and closed issues it did not own (K-23) - VacuaInterval-GraphicNovel

Cause (K-23): the B44 canon drift watch runs unattended every Monday, downloads two upstream archives, and opens or closes a GitHub issue from the result. It hashed source files without checking UTF-8, had only socket timeouts on downloads, echoed untrusted baseline keys in errors, closed any open issue with the drift title, and put raw paths in the issue body. A bad download, hostile path or overlapping run could therefore look clean or change an issue the watch did not own.

Evidence: adversarial local tests were added first to `tests/test_canon_drift_check.py`. On the old code 13 tests failed and 2 errored: a non-UTF-8 source was accepted; a hanging or slow source had no total deadline inside the 10-minute job limit; baseline path errors echoed the key; a clean run closed an unowned issue; a second runner closed a fresh drift issue; the issue body kept backticks, angle brackets, `@` mentions and links. The 50 MB source, empty source, HTTP 200 HTML page, missing or bad baseline JSON, duplicate key, missing hash, absolute path and `..` path were already refused. After the fix, 26 tests in `test_canon_drift_check.py` pass (37 with `test_canon_sources_check.py` and `test_ci_workflow_shape.py`), the full local 15-check gate prints `OK: all 15 checks passed`, and the pre-push checker reports 0 findings.

Fix: `KingVacua/VacuaInterval-GraphicNovel` PR #56 (merge `a27e36e06447648b726885c1aabb811bfb7a2883`). `canon_drift_check.py` rejects non-UTF-8 source files, gives each repo fetch a 120-second total deadline (max 240) with chunked reads, names only `docs/CANON-BASELINE.json` in baseline errors, and gains `--issue-action` with a managed marker and `Last handled:` time. A clean run closes only old managed issues; issues handled within 15 minutes are skipped with a plain `Decision:` last line; issue paths are reduced to `[A-Za-z0-9._/-]` and cut to 500 characters. The existing `canon-drift` concurrency group with `cancel-in-progress: false` stays. No live drift workflow was dispatched. The PR runs `50507236482`, `50507236498`, `50507236484`, `50507194672`, `50507194687` and `50507194651`, and the newest main runs `50509029220`, `50509029236`, `50509029205` and `50509029318` at the merge commit are green.

Rule (K-23): an unattended watcher must refuse hostile or broken input with one plain `Error:` line and exit 1 before it can look clean, and must give every network fetch a total deadline inside the workflow's timeout. It must own its issue with a marker and timestamp, close only an old issue it opened, skip on a recent overlapping run with a plain `Decision:` last line, and show untrusted paths in a plain safe form with no Markdown, HTML, mentions or links. Test each of these with a failing test before the fix, using hostile files, bad baselines, a hanging server and a fake `gh` CLI.

## 2026-12-19 - registry writes and heartbeat trusted happy paths (K-24) - Orca

Cause (K-24): the Orca registry validator and heartbeat CLI handled normal files but not hostile or broken ones. A registry could name a missing `related` engine, accept a name with a trailing newline, or carry 10,000 entries or a 500,000-character field without a bound. Writes had no writer lock, a stale healthy heartbeat snapshot could remain when the registry became invalid YAML, a wrong or backwards clock was not checked, and hostile names or statuses reached errors and snapshots raw with tokens, emails or local paths. Nothing guarded the atomic-write and overlap rules.

Evidence: local reproduction before the fix. The new 33 tests in `tests/test_registry_adversarial.py` gave 27 failures and 9 errors on the old code (including subtest failures). Examples: the 1 MiB file, 10,000 entries and 500,000-character field passed; `orca\n` passed the slug check; a dangling `related` passed; a healthy snapshot stayed healthy when the registry was invalid; two writers overlapped; hostile names/statuses appeared raw in output and snapshots; and no lock existed. After the fix all 164 repository tests pass, the canonical registry validates, and `make test` passes. The CI job `test` and its `python -m unittest discover -s tests -v` step were kept.

Fix: `KingVacua/Orca` PR #45 (merge `f89a21c3a37a24e25aaac8f395333b4efd8b5dd7`) adds `tests/test_registry_adversarial.py` (33 tests) and fixes the smallest code paths in `validator.py` and `cli.py`: one plain `Error:` line for refused input, `related` existence and strict slug/date checks, caps of 1 MiB / 1000 entries / 4096 field characters / 128 list items, a parent-directory `flock` around temp-file + fsync + replace writes, monotonic UTC heartbeat timestamps, replacement of a stale healthy snapshot on invalid input, and escaped/redacted reports and snapshots with no absolute local path. The guard test fails if the CI job or the overlap/atomic-write rules are removed. The PR runs `50511301044`, `50511301059` and `50511301057`, and the newest main runs `50511434544`, `50511434534` and `50511434526` at the merge commit are green. No registry field set or canonical schedule changed.

Rule (K-24): test a governed registry and its published snapshot with bad inputs, big inputs, concurrent writers, a full disk, a read-only folder, a half-written file, an invalid registry and a bad or backwards clock before trusting a green happy-path run. Refuse with one plain `Error:` line and write nothing; keep old output readable and never leave a healthy snapshot when the source is not healthy; bound reads, counts and field lengths before looping; escape and redact untrusted text, paths, tokens and emails in reports; and keep a guard test that fails when the overlap or atomic-write rule is removed.

## 2026-12-19 - profile monitor trusted one record and library date parser (K-25) - Helios

Cause (K-25): the Helios profile monitor validated one acceptance record but not sibling active records, so two records could claim the same `profile_id`. It used `datetime.fromisoformat`, which accepted `+05:99` as a time zone offset, and its errors put the absolute local path plus raw status or field text into the report. On invalid input it still wrote a failure report. A future-dated stale lock after a clock jump back looked live because its age was negative.

Evidence: local reproduction before the fix. The new 22-test suite in `tests/test_profile_adversarial.py` failed on the old code for duplicate active IDs, the `+05:99` offset, a report written on bad input, absolute paths and raw hostile status/field labels in output, and the future-dated lock. After the fix all 50 tests pass (28 existing + 22 new), the canonical profile validates, and `hooks/pre-push-audit.sh --check` reports 5 passed and 0 warnings. The existing job name `audit` and CI step stay.

Fix: `KingVacua/Helios` PR #14 (merge `c0951c51877ecba0d9d03c97e2edc6566a356c15`) adds `tests/test_profile_adversarial.py` and small fixes in `tools/repo_health.py`: duplicate active `profile_id` refusal with an exception for a record named by `supersedes.record` and a 256-entry baseline bound; explicit timezone offset range checks; relative error labels and safe escaped/redacted labels for paths, tokens, emails and hostile text; no report written on invalid profile input (an old report stays); a future-dated lock with no live holder is treated as stale after a clock jump. The guard test fails if the `2026-11-01` floor or the atomic temp+fsync+replace write is removed. The PR run `50514511679` and newest main run `50514583327` at the merge commit are green. No workflow or Jermont-owned rule changed.

Rule (K-25): do not trust one record or a library date parser as the whole input check. Check sibling active records for duplicate identity, but allow the historical record named by `supersedes.record`; validate time zone offset digits and ranges yourself; write no report and show no absolute path, token, email or raw hostile label on refusal; and treat a future-dated lock with no live holder as stale when the clock moves back.

## 2026-12-19 - float floor silently under-sized a trade and money rounding was not one rule (K-26) - Stocks-Financial

Cause (K-26): `position_size` used `math.floor` on binary floats, so `position_size(100, 1, 0.99, 0.01, 1.0)` returned 99 while the exact Decimal floor is 100. Money rounding was implicit and repeated per call instead of one named rule, and the repo had no trade-file helper for missing or bad input, out-of-order or same-time rows, time zones, future dates, oversells or negative positions, fees or deposits above the trade, concurrent writers, a full disk, a read-only folder, hostile notes, or deterministic reports.

Evidence: local reproduction before the fix. On the old code `position_size(100, 1, 0.99, 0.01, 1.0)` returned 99, and the new 57-test `tests/test_trader_adversarial.py` failed first on the missing ledger and old rounding. After the fix all 178 tests pass (121 existing + 57 new), `docs/RISK_POLICY.md` states the rule, and `hooks/pre-push-audit.sh --check` reports 5 passed and 0 warnings. The existing CI job `test` runs `pytest -q` unchanged. PR runs `50516895652` (CI) and `50516895679` (pre-push audit) and newest main runs `50517013406` (CI) and `50517013487` (pre-push audit) at merge `c83fe7432b12d5206ebe1c43a05ee0dfa64a457a` are green.

Fix: `KingVacua/Stocks-Financial` PR #15 (merge `c83fe7432b12d5206ebe1c43a05ee0dfa64a457a`) adds `apollyon_trader/money.py` with one money rule (`ROUNDING = ROUND_HALF_UP` to cents through `Decimal(str(value))`) and exact `floor_shares`; fixes `position_size` in `apollyon_trader/risk.py` to use Decimal share flooring and keep the overflow return of 0; and adds bounded `apollyon_trader/ledger.py` for `.json` and `.csv` rows with an exact schema, plain `Error:` refusals before any write, aware ISO timestamps with explicit offset range checks and future refusal, UTC sorting with a full deterministic tie-break, oversell/negative-position and fee/deposit guards, atomic temp+fsync+replace writes, bounds on numbers and field lengths, hostile text refusal, omitted notes, and no local path, token or account number in reports. Existing risk, config and broker money fields stay floats for compatibility; the ledger uses Decimal. The guard test fails if the rounding rule, guards, atomic write, CI wiring or live-order switch is removed. No workflow or Jermont-owned rule changed.

Rule (K-26): never floor or compare money or share counts in binary floats. Convert through `Decimal(str(value))`, use one named rounding rule for money, round each line part before summing so totals never drift, and keep fractional quantities exact or refuse them. Validate every numeric bound, exact schema and timezone offset range; sort by UTC with a full deterministic tie-break so file order cannot change report bytes; refuse oversells, negative positions and fees or deposits above the trade before any write; keep old output readable with temp+fsync+replace; omit hostile notes and local paths, tokens and account numbers from reports; and keep one guard test for the rounding rule and guards.

## 2026-12-19 - shared canon source writer could change LOCKED sections and trusted happy-path input (K-27) - VacuaInterval-Canon

Cause (K-27): `VacuaInterval-Canon` had strict entry checks and a safe file helper, but no bounded reader/writer contract for the shared canon source itself. A source could lack a marker or have two markers, lack a required field, carry a duplicate id, use mixed or lone-CR line endings, contain a BOM or CRLF that changed on write, exceed size or section bounds, or carry hostile text into reports. The central write helper used temp+replace without `fsync`, did not check a read-only parent folder or make append atomic, and no guard stopped an `OPEN` patch or any tool write from changing, removing or unlocking a `LOCKED` section or from setting `LOCKED` without the owner. A caller could also put local paths, tokens or email addresses in output.

Evidence: local reproduction before the fix. The new `tests/test_canon_source_adversarial.py` failed first against the missing source helper, then passed 42 tests covering missing, empty, bad JSON, bad Markdown front matter, wrong type, missing field and duplicate id input; no marker, two markers, an `OPEN` patch changing a `LOCKED` section and a `LOCKED` section with no owner note; two writers at once, full disk and read-only folder; BOM, CRLF, lone CR, mixed endings and no final newline; a 5 MiB file, 10,000 sections, a 200,000-character body and one long line; hostile quotes, `$(...)`, backticks, a newline in a title, Markdown links and RTL text; two runs with different `PYTHONHASHSEED` values giving the same bytes; and reports with no local path, token or email. All 179 tests pass locally, `scripts/doc_truth_check.py` reports `OK: doc truth passed all checks`, and `hooks/pre-push-audit.sh --check` reports 5 passed and 0 warnings.

Fix: `KingVacua/VacuaInterval-Canon` PR #30 (merge `2474250a85a19a939224bb67d7652ed831f3f535`) adds `scripts/canon_source.py` for JSON and Markdown front matter with one `VACUA-CANON-SOURCE` marker, required section fields, duplicate id refusal, owner-note rule for `LOCKED`, encoding/newline preservation, size/section/body/line bounds, safe labels, deterministic content-free reports and no shell call. It adds central LOCKED enforcement in `scripts/safe_files.py`, temp+`fsync`+`os.replace` writes for write and append, and read-only folder refusal. The existing `checks` CI job keeps its name and gains one explicit shared-source test step. PR runs `50522487619` (pre-push audit) and `50522487667` (CI) are green, and newest main runs `50522691400` (pre-push audit) and `50522691216` (CI) at the merge commit are green. `docs/audits/canon-source-adversarial.md` lists the book, game and site reader places to fix in their own repos. No canon entry, story, name, changelog entry or `LOCKED` section changed, and no other workflow changed.

Rule (K-27): a shared source reader and writer must bound file size, line length, section count and body length before reading or writing; refuse missing, empty, bad, wrong-type, missing-field, duplicate-id, markerless, two-marker, encoding, mixed-ending and lone-CR input with one plain `Error:` line and no write; preserve BOM, line endings and final-newline state; and print deterministic reports with only safe ids, statuses, counts and a digest, never titles, bodies, local paths, tokens or emails. A `LOCKED` section is immutable to every tool: refuse any write that changes, removes or unlocks it or sets `LOCKED`, because only the owner locks canon. Keep the atomic temp+`fsync`+replace rule and one guard test that fails if the `LOCKED` refusal or atomic-write rule is removed.

## 2026-12-19 - blocking store work stalled an async route and a pipe hid a failing Postgres test (K-28) - vacua-site

Cause (K-28): `/join` was async but ran synchronous validation, schema checks, store calls and writes directly on the event loop, so concurrent signups queued behind one event-loop turn; the same full schema setup and validation also ran on every store call. Moving the work to worker threads exposed two more problems: SQLite limit checks and writes raced or serialized badly, and a process-wide lock plus a fresh Postgres connection for every store call made the 200-join Postgres case reach 4.5 to 8 seconds or timeout. The existing Real Postgres CI step also piped `pytest` into `tee` without `set -o pipefail`, so a failed 200-join test showed a green job because `grep` found the other passed tests.

Evidence: baseline on merged main `9f43879` (PR #78), local `join_200` slowest 2.556 s and p95 2.428 s. After the change local `join_200` was 1.242 s slowest and 1.178 s p95; CI SQLite was 0.758 s / 0.730 s; CI Real Postgres was 1.748 s / 1.711 s with `20 passed`. All 50 and 200 concurrent guard cases passed under the 180 s limit, with flood posts accepted 2 and refused 48 and 50 simultaneous signups matching rows with no duplicates. Two guard tests fail if a blocking database call runs on the event loop in a request handler or if schema checks run again on every store call. Before the Postgres connection fix the same CI case measured 4.573 s / 4.422 s and another run timed out at 8 s; before `pipefail` that failing test still produced a green job.

Fix: `KingVacua/vacua-site` PR #79 (merge `c913092039f777ab166ce591152aa2647df2e9ef`) moves `/join` blocking store, mail and response work to one default `asyncio.to_thread` call per request and moves form guard store and refusal writes to worker threads, with refusal lines, status codes and write order unchanged and no new thread pool, driver or job queue. Schema setup and validation run once per process and target at startup and first use; explicit `ensure_table()` still validates, SQLite's header cookie still catches outside DDL, and Postgres repairs a dropped table once on `add`. SQLite keeps one process lock and shares one connection and one transaction per `/join` request; Postgres uses per-key transaction advisory locks and shares one connection per request with the same per-call commits and rollbacks. It adds the two guard tests, the 200-concurrent Real Postgres test, and `set -o pipefail` on the Real Postgres pytest step. PR runs `50524022785` (site tests), `50524022773` (pre-push audit) and `50524022770` (signup e2e) are green; newest main runs `50524410521` (site tests, three jobs), `50524410689` (pre-push audit) and `50524410561` (signup e2e) at the merge commit are green. No Render plan, region, worker, database or public page changed.

Rule (K-28): in an async web route, every blocking database or file call on the request path must run in a worker thread, one call per request, without changing refusal lines, status codes or write order. Check the schema once per process and target, and keep an explicit full validate path. Serialize SQLite writes in one request transaction and use database advisory locks keyed by the limit key on Postgres instead of a process-wide lock; share one connection per request so a burst does not open hundreds of connections. Run the same concurrent case against the real database in CI, and put `set -o pipefail` on any `command | tee` CI step so a failing test cannot look green.

## 2026-12-19 - prompt library accepted hidden instructions, secrets, and paste-breaking text (K-29) - vacua-prompt-library

Cause (K-29): the prompt library validated catalog shape but let hidden characters, HTML comments and system-instruction lines pass silently, accepted secret-shaped text, and wrote compiled `.md` files without protecting a prompt that contains backticks or `---`. It had a 1 MiB file cap but no prompt-count, body, title, line-length or Markdown front-matter bounds; reports could echo local paths, tokens or emails. A prompt that leaks a secret, carries hidden instructions, breaks when pasted, or differs every read could spread to every tool that copies it.

Evidence: local reproduction before the fix. The new `tests/test_adversarial.py` gave 44 failures on the old code: bad Markdown front matter, wrong types, missing fields, duplicate ids and ids with spaces or slashes; zero-width characters, bidi overrides, a mid-file BOM, HTML comments and `SYSTEM:` lines silently passed; API key, `ghp_`, `sk-`, `AKIA`, private-key and long base64 shapes passed; hostile backticks, `---`, `$(...)`, tabs and a long line were not safe Markdown; 5,000 prompts, a 100,000-character body and a 300-character title passed; reports and errors leaked paths, tokens and emails. After the fix all 54 new tests pass and the full suite passes 160 tests; `python prompt_guard.py check` prints `OK: 14 prompts sha256=6bd4324912f49a4d7891a375e2b13959aa83a38bf267b1df2dfd1313320042fa`; `hooks/pre-push-audit.sh --check` reports `PUSH ALLOWED — 5 passed, 0 warning(s)`. No public prompt text changed.

Fix: `KingVacua/vacua-prompt-library` PR #16 (merge `4e6714232a27dc05e19547291d33abaefb6310e1`) adds `prompt_guard.py` and extends `propel.py` with plain `Error:` input and front-matter refusal, hidden-character and secret checks, bounds (1 MiB file, 1,000 prompts, 20,000-character body, 200-character title, 20,000-character line), safe Markdown output with JSON front matter and a fence longer than any backtick run, and deterministic reports with no local path, token or email. The existing CI `test` job keeps its name and gains explicit adversarial-test and checker steps; guard tests cover the secret and hidden-character checks. PR runs `50525551541` (CI), `50525551469` and `50525531807` (pre-push audit) are green; newest main runs `50525692664` (CI) and `50525692613` (pre-push audit) at the merge commit are green. `docs/audits/prompt-library-adversarial.md` lists the author rules. No other workflow changed.

Rule (K-29): a prompt library is untrusted input even when its catalog is valid JSON. Refuse missing, empty, wrong-type, missing-field, duplicate-id, invalid-id and bad Markdown front-matter input with one `Error:` line and no write; refuse zero-width or bidi characters, a mid-text BOM, HTML comments and system-instruction lines; refuse API key, `ghp_`, `sk-`, `AKIA`, private-key and long base64 shapes without echoing them; bound file size, prompt count, body, title and line length before read or write. Store compiled prompts in Markdown with JSON front matter and a fence longer than any backtick run in the body so triple backticks, `$(...)`, a lone `---`, tabs and long lines stay literal and the file still parses. Make reports deterministic and print only safe ids, counts and digests, never local paths, tokens or emails; keep guard tests for the secret and hidden-character checks.
