# Release monitor operation and protection plan

Proposed value: near-real-time PR, review, deployment and polling observations without privileged writes.

## Delivered scope
release_monitor.py uses GitHub CLI GET requests only. It exports current PR head, individual check IDs, review observations, accessible branch protection/effective rules, environment metadata, polling history and GitHub deployment statuses. It does not evaluate every GitHub merge rule, resolve review threads, read secret values, set protection rules, approve a release or mutate production. Unknown API resources remain explicitly UNKNOWN.

This commit is not the same byte-for-byte package as the earlier local dashboard download; it stages a smaller self-contained JSON/HTML snapshot monitor with its tests and release checklist. No hosted service, external watcher, provider adapter or credential installation is claimed.

## Start privately
Prerequisites: approved authenticated gh CLI and Python 3.10+. Run gh auth status. Never paste tokens into the repository or chat.

python3 ops/ci-response/release_monitor.py --watch --repo KingVacua/VacuaInterval --pr 19

Snapshots are written to release-monitor-output/status.json and index.html. Open index.html privately; it refreshes the displayed snapshot every ten seconds. Collection waits at least thirty seconds between cycles, plus API latency. This is not hard real-time. Stop with Ctrl+C. No persistent daemon is installed. A one-shot command omits --watch.

Do not treat an old file as current: require fetch_state=OK and last_success_epoch within ninety seconds of the present time. If the process stops, the file cannot update its own status. The HTML intentionally displays timestamps and does not authorize release. Do not publicly serve private snapshots or commit them to Git.

## Protection configuration remains separate
Require exact, unique CI contexts through main protection/rulesets. This commit names only the package job uniquely: CI response package validation. Other jobs named test are deliberately untouched until their workflow identity and dependent rules are inspected. If an existing rule requires the old package job name, migrate that context deliberately; no rule change is implied by this file.

Recommended source controls: PR entry, appropriate independent review, owner review for .github/workflows and ops/ci-response, stale approval handling, resolved review threads, and restricted force pushes/deletion/bypass. Their actual enforcement must be checked in repository settings; a checklist is not enforcement.

Current reporting job has no environment binding. A dedicated main-only runtime environment is optional; it requires a separate reviewed workflow edit and environment settings. Recurring human approval on every scheduled polling job conflicts with unattended operation. Keep one-time release approval separate from recurring polling. Private-repository environment capabilities depend on the GitHub plan.

## Limitations and acceptance
Partial API access may produce UNKNOWN protection/environment data. Empty GitHub deployments do not prove no deployment exists. Provider deployments need a separate adapter. After merge, the collector queries deployments at the recorded merge SHA; platform-specific artifact identity still needs validation. Current-head review counts are observations, not proof GitHub's full review policy is satisfied. Poll history can include old versions: verify workflow configuration and run SHA before certifying current operation.

The read-only monitor does not emit remote alerts. No Slack/webhook channel is configured by this commit. No PR description update, review request, draft transition, merge, settings write or live activation is included. These are separate confirmed actions. Use RELEASE-CHECKLIST.md as the master gate map.

Run the package CI and security gates after pushing. Local unit tests cover summary behavior only; authenticated API access, browser behavior and full polling integration require explicit validation. Never relax the existing security policy merely to pass this change.
