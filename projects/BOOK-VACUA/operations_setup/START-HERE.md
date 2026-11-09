# Vacua setup toolkit: start here

No code writing is required. Installation activates isolated toolkit tests on the
integration branch. Operational workflows remain separately gated and need their
reviewed source on the default branch before browser dispatch is usable. This is not
a merge, deployment, secret provisioning, or proof live settings are ready.

## Your shortest checklist
1. Approve installation on the integration branch; inspect hosted toolkit test results.
2. Resolve existing required CI failures before a separately approved merge.
3. In Settings -> Environments -> db-hygiene-audit, verify an independent reviewer,
   Prevent self-review, and exactly the default branch as a branch-only policy.
   Review/disable administrator bypass separately. If the private-repository plan lacks
   required-reviewer support, STOP; do not make the repository public or weaken policy.
4. Enter database credentials directly in GitHub, never in chat. Use only a read-only
   principal in a dedicated test database. DB_HYGIENE_DATABASE is a repository variable.
5. Enable only HYGIENE_SETUP_ENABLED first. Run Hygiene setup readiness from Actions.
   Approve the environment request, then read its report. UNKNOWN is not a pass.
6. After review, enable HYGIENE_TASK_LAUNCHER_ENABLED and choose test. Inspect the
   actual target workflow: REQUEST_SUBMITTED is not test completion.
7. Validate real PostgreSQL tests without skips, then the existing read-only audit.
   DB_HYGIENE_AUDIT_ENABLED is separate; no cleanup or production deployment is enabled.
8. Verify desktop GitHub web/email notifications. Slack is not needed.

## Buttons after installation on the default branch
- Hygiene setup readiness: reads metadata and checks effective configuration presence.
  Normal GITHUB_TOKEN may not read environment secret metadata; UNKNOWN is intentional.
- Hygiene secret maintenance: preview/apply ONE staged replacement environment secret.
  It does not create or rotate a password in the actual database.
- Run approved hygiene task: only existing tests or read-only audit, not arbitrary work.

## Optional secret-management authorization
Only needed if using the automated replacement button. Store in the protected
environment, directly via GitHub settings:
- HYGIENE_DATABASE_URL_NEXT: intended replacement read-only test database URL.
- HYGIENE_SECRET_MANAGER_TOKEN: short-lived selected-repository authorization with
  Environments read/write and Actions read. No Contents write or Administration write.
  Validate actual endpoint access. Expire/revoke temporary authorization after setup.
Default GITHUB_TOKEN cannot be granted invented administration/secrets permission keys.
The token is broader authority than the wrapper; protect workflow/script edits and
never expose it to PR tests. GitHub App minting/key custody is not implemented here.

Run preview first, review the result, then apply in a separate approved run. The only
target is DB_HYGIENE_AUDIT_DATABASE_URL. Success verifies metadata, not stored content
or connectivity. Revoke old database credentials separately after controlled overlap.
Old secret values cannot be retrieved for rollback; retain recovery material only in
an appropriate provider/vault, never repository files or artifacts.

## Optional desktop menu
Install Python 3.11+ and GitHub CLI, then sign in once with
`gh auth login --hostname github.com --web`. Windows: START-WINDOWS.cmd. Mac/Linux:
START-MAC-LINUX.sh. Menu: inspect, private secret entry, tests, audit, settings.
Secret entry uses a hidden prompt and stdin to gh, not process arguments. An actual
credential must already exist; the helper cannot invent/recover it.

The chat connector still lacks secret/settings management and workflow dispatch.
These files provide a hosted/user-operated path, not additional connector powers.
You retain account authorization, private credential entry and protected approvals.
The assistant prepares/tests source, performs approved repository writes and inspects
available checks. No unscheduled background work is implied.
