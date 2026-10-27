# BOOK-VACUA automated Render worker: deployment candidate

## Delivered versus active
The independent observer is installed at f0d56657058f79d97ac8889a58ab90fefd46ca2f. This package adds a Render Blueprint, lifecycle adapter, build gate, regression tests and CI. Local tests use SQLite, filesystem fixtures and fake network interfaces. Render API validation, real GitHub polling, real webhook delivery, host deployment and billing are NOT complete. Render is disconnected; reconnect via Settings > Connectors. Never paste secrets into chat.

## Proposed resources and automation
One paid 0.5c-512mb background worker and one 1 GB persistent disk; one process, no public ingress, no database server and no autoscaling. A worker is appropriate for continuous outbound polling and does not accept inbound HTTP. Use the custom Blueprint path projects/BOOK-VACUA/adaptive/monitor/render/render.yaml. The service name is proposed, not a resolved existing Render service ID. Inspect workspace collisions and approve the resource/cost before applying it. Region is deliberately unspecified until workspace review; the platform default is not a user-selected location.

Source is main in KingVacua/VacuaInterval. Render must separately have authenticated GitHub access; an API connector connection alone does not authorize source cloning. autoDeployTrigger: checksPass enables subsequent relevant deployments after repository checks pass. Build filters exclude story-only changes. The build command ALSO runs the actual 19 observer tests and at least 11 lifecycle tests, so a skipped/unrelated GitHub check cannot substitute for local build tests. Render treats neutral/skipped GitHub checks as passed; protected required checks and independent code review remain essential. The first creation/manual deployment is a separate approval, not made safe merely by that auto-deploy setting.

## Startup, state and shutdown
The adapter checks required configuration, HTTPS receiver identity, a signing key of at least 32 characters, disabled log excerpts, absolute symlink-free state path, and a 64 MiB free-space floor. It takes the same exclusive worker.lock as the installed observer, opens SQLite and runs quick_check before polling. It reuses the approved observer functions and adds monitoring of the Render regression workflow. It does not rewrite the observer or narrative sources.

State is /var/data/book-vacua; only the attached disk is persistent. Logs and status never print configured credential values. A READY snapshot means the poll succeeded, no alerts remain pending, and maintenance reported no error; DEGRADED/ALERTS_PENDING are not green. next_poll_at distinguishes rate-limit waiting from current status. SIGTERM/SIGINT interrupt waits and stop initiating new deliveries. An in-flight call may outlast Render's shutdown window and be killed; the durable outbox plus receiver idempotency makes retry safe, not exactly once.

Do not configure a web-only HTTP healthCheckPath on this worker. No externally accessible dashboard is provisioned. Worker startup does NOT prove API readiness; acceptance requires real polling and receipt of a fresh signed heartbeat. Configure an independent external dead-man receiver to alert on missing fresh heartbeats and monitor Render deploy/process failures. The stopped worker cannot alert about itself, and an unavailable webhook cannot deliver its own outage alarm.

## Backup and capacity
Online SQLite backup runs at most daily and retains three local copies. Each copy is made through SQLite's backup API, not by copying a live WAL database. Sent alert/associated inspection state is pruned after 30 days; undelivered alerts are retained. Consequently delivery dedup retention is 30 days, not forever. The wrapper checks disk capacity and records/queues maintenance failures. An indefinitely failed webhook can still fill disk: external capacity alerts and operational intervention are necessary.

These backups share the same disk and are not off-site disaster recovery. Back up to an approved external encrypted store before claiming disaster protection. Restore was unit-tested locally, not rehearsed on Render. Preserve state before rollback. Never automatically restore a database during startup or discard pending alerts to obtain green status.

## Availability and release controls
Render disks prohibit horizontal scaling and disable zero-downtime deployment. Expect a brief observation gap on deploys. Do not set a custom shutdown-delay claim for a disk-backed service. If zero-downtime multi-instance operation becomes required, migrate queue/cursors/dedup into a shared durable database with lease/fencing semantics; that is a separate architecture and budget, not enabled here.

Validate the Blueprint with the authenticated Render validation API/CLI after connecting. YAML parsing and local policy checks are not Render server validation. Approve service, disk, workspace, region and current price before provisioning. Set the four sync:false secrets in Render's secret manager, including a repository-scoped Actions:read credential. GitHub App installation-token renewal is NOT implemented; use a host-managed refresher or an appropriately scoped/rotated token. Never put a Render API key or GitHub write token inside this worker.

For a new service, choose a current supported Python 3.10+ patch version in the host settings and test that runtime. This package checks the minimum version but does not pretend the platform default is an immutable runtime. Additional secrets introduced later must be set on the service: sync:false prompts on first Blueprint creation, not every update.

## Acceptance and rollback
After exact-file approval: verify commit contents; pass hosted CI; validate the Blueprint; approve provisioning; configure secrets; verify process, source commit and persistent mount; observe actual GitHub run ID/conclusion and fresh signed webhook; test an authorized disposable failure; restart and verify dedup/cursor recovery; verify rate-limit waiting; verify backup restore; and deliberately stop the worker to test the external dead-man alarm. Only then mark live.

On regression, disable auto-deploys through a separately approved Render change and deploy the last verified source revision. Keep pending deliveries/state. Do not assume code rollback also rolls back SQLite state. No automatic source repair, credential mutation, arbitrary log-driven shell execution, public dashboard or paid resource creation occurs in this package.

Sources: https://render.com/docs/blueprint-spec ; https://render.com/docs/background-workers ; https://render.com/docs/disks ; https://render.com/docs/deploys .
