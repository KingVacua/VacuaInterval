# Enforced polling activation boundary

Proposed value: merge reviewed polling code without implicitly activating incident writes; require a separately authorized runtime switch.

## What this patch enforces
The report job references polling-runtime and runs only in KingVacua/VacuaInterval, on refs/heads/main, when the pre-job configuration variable CI_POLLING_ENABLED equals the string true. Missing or false skips reporting. Both manual and scheduled runs share this guard. A skipped job is not proof of working polling.

This is an opt-in control, not an immutable authorization record or substitute for branch protection. Repository/organization variable administrators can change it. Inspect inherited organization variables too. Do not define CI_POLLING_ENABLED at environment scope: environment variables are unavailable for this pre-job decision and could confuse later observations. Use an explicit repository variable, initially false, and restrict settings access.

## Configuration order: repository administrator
1. Verify repository visibility, owner plan and environment-feature entitlement. Do not infer a tier from a 403/404.
2. Inspect any existing repository/organization CI_POLLING_ENABLED value. Confirm no unexpected true value before merging. Explicitly set the repository variable false.
3. Pre-create polling-runtime. Workflow references may create an unprotected environment if absent; do not rely on implicit creation.
4. Select custom deployment branches/tags: exactly branch main, no allowed tags or other branch rules. Read back all patterns.
5. Runtime required reviewers: none. Runtime wait timer: disabled (API zero). Inspect any custom protection rules for unattended compatibility.
6. Configure only selected environment secrets: CI_SLACK_BOT_TOKEN and/or CI_INCIDENT_WEBHOOK_URL plus CI_INCIDENT_WEBHOOK_SECRET. Configure optional CI_SLACK_CHANNEL and CI_INCIDENT_ASSIGNEE variables. GitHub-only reporting needs no external notification secrets. Review unnecessary repository-level secret copies. Never expose secret values in logs or evidence.
7. Verify main branch protections/rulesets and current-SHA CI/security review. Record approval of the exact revision.
8. Merge only after separate explicit authorization. Confirm main contains this switch and environment binding. Prior RELEASE-MONITOR.md statements saying the reporter has no environment binding are superseded by this patch.

## Authorized activation: release operator
After the above evidence is accepted, set the repository variable CI_POLLING_ENABLED to true using Settings > Secrets and variables > Actions > Variables. This permits both subsequent schedule events and manual runs. It does not dispatch a run by itself. Then use Actions > CI incident reporting > Run workflow, selecting main.

Inspect the report job, diagnostic artifact and controlled failure incident receipts. Verify repeat suppression and a later event=schedule run. A no-candidate run proves execution, not notification delivery. Reconcile the released SHA, selected workflow coverage and known 24-hour creation-window limitations. Install independent heartbeat monitoring and record operational acceptance.

## Timers and plan rules
The existing cron is minute 11,26,41,56 each hour; timing is not guaranteed. The ten-minute job timeout is not a deployment wait timer. Do not add a reviewer or wait timer to every recurring runtime job.

An optional separate activation environment could use independent review, prevent self-review and a five-minute wait where the plan supports it. It is NOT implemented by this patch and would not itself control future scheduled jobs without the explicit switch. GitHub wait timers apply to each referencing job; enabled values are 1–43200 minutes.

On GitHub.com, public repositories on current plans support environment controls. Private Pro/Team repositories support environments, secrets and deployment branches, but required-reviewer/wait-timer gates require eligible Enterprise support for private repositories. Verify the actual entitlement, including internal repository access. Do not change visibility merely to unlock controls.

## Stop and recovery
Set the repository CI_POLLING_ENABLED variable to false to prevent subsequent jobs from passing the guard. This does not cancel a job already running or waiting for protection approval; inspect and cancel those runs separately. Already delivered issues/notifications are not rolled back. For an emergency, disable the workflow and cancel active runs through GitHub Actions, with incident-owner authorization. Re-enabling requires the same verification and activation evidence.

## Scope and limitations
This commit changes workflow code only. No environment, branch restriction, timer, secret, repository variable or GitHub plan is created or modified by the push. No merge, workflow dispatch, settings write or external notification is authorized by this document. Checklist/dashboard action links remain navigation only; they are not a privileged control plane.

Official references:
- https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments
- https://docs.github.com/en/actions/reference/variables-reference
- https://docs.github.com/en/rest/deployments/environments
