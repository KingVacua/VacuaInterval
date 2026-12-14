# BOOK-VACUA independent Actions run monitor

Status: built and locally tested; not an active hosted service. Scope: KingVacua/VacuaInterval, main, the adaptive/reconciliation/approved-repair/monitor-regression workflows. No Brain/Bible edits, workflow reruns, permission changes or repository writes are performed by this observer.

## Run
Use Python 3.10+ on a Linux worker, with a persistent private disk and one process. Start command: python3 projects/BOOK-VACUA/adaptive/monitor/run_monitor.py. Append --once for authenticated smoke testing. The worker polls every 60 seconds by default, including queued/running/completed states. status.json is an atomic private status feed, not an externally hosted dashboard. Do not put the database in source control.

Inject these through the host's secret manager, never a commit, chat, example value or CLI argument:
- GH_MONITOR_TOKEN: GitHub App installation token or fine-grained token limited to this repository, Actions:read. Installation tokens need host-managed refresh before expiry; a static expired token degrades and alerts instead of authenticating magically.
- ALERT_WEBHOOK_URL: approved HTTPS generic receiver endpoint.
- ALERT_WEBHOOK_HOST: exact lowercase hostname of that endpoint.
- ALERT_HMAC_KEY: separate random signing secret shared with the receiver.
- MONITOR_STATE_DIR: private persistent directory for SQLite/WAL, process lock and status.json.
- Optional POLL_SECONDS: default 60, minimum 15.
- Optional INCLUDE_REDACTED_EXCERPTS=1: off by default. Even heuristic redaction cannot prove arbitrary logs contain no secrets. Prefer metadata-only alerts.

The generic receiver must accept JSON, verify X-Monitor-Signature (sha256 HMAC of timestamp + '.' + exact body), reject stale timestamps, and deduplicate Idempotency-Key. This is not a native Slack/Discord payload adapter. Return a 2xx only after durable acceptance. Delivery is at-least-once; a crash after acceptance and before local acknowledgment may resend. No webhook destination has yet been approved/configured.

## Poll and recovery behavior
On first startup, scan a 24-hour horizon plus five-minute overlap, and independently inspect the latest run even if older. Later cursors are persistent; in-flight runs hold the cursor back. Run-attempt identifiers separate reruns. Each endpoint is bounded to three pages of 100 entries; incomplete coverage is an error, not healthy status. Old history beyond this horizon is not a complete audit archive. High volume needs a reviewed larger scan budget or event ingestion.

Failed jobs' plain-text logs are parsed for Python tracebacks, Actions error annotations and common exception signatures. Logs exceeding 2 MiB, expired logs and unavailable logs are marked UNAVAILABLE_OR_LIMITED; the build still alerts. The parser is heuristic, not a root-cause oracle. Signed GitHub log redirects are fetched without forwarding the GitHub token. Arbitrary redirects and unexpected storage hosts are rejected. DNS/public-address checks reduce SSRF risk; production egress policy is still required to close DNS-rebinding/routing gaps.

SQLite outbox state survives restarts. Successful sends are marked only after the receiver accepts. Failure backoff includes jitter and honors numeric Retry-After/rate reset headers; bounded per-poll API work prevents unlimited scans. Retrying a permanent auth/receiver configuration error cannot repair the credential; inspect degraded status. A stopped worker cannot alert about itself.

## Recurrence prevention and observability
Alerts include build failure/cancellation/timeout, stuck queued/running runs older than 30 minutes, stale/missing adaptive runs, missing/expired successful baseline artifacts, monitor API errors, and a successful-poll heartbeat every 15 minutes. Inspect pending_alerts: POLL_OK means API inspection completed, not that alert delivery succeeded. latest run status is separate from monitor health. A heartbeat carries observation time; an external dead-man receiver must not treat a delayed backlog heartbeat as fresh. Configure an external watchdog for absent fresh heartbeats and worker restarts. That external service is not provisioned here.

The adaptive workflow schedules every 15 minutes; GitHub may delay/drop scheduled events. Keep this worker outside Actions for genuine independent polling. Store status/db privately; do not expose status via an unauthenticated web host. Back up/restore the state disk, rotate credentials, monitor disk usage, enforce single-instance placement and require protected checks/independent review before changing automation. Do not automatically modify code from failed log text. Use reviewed exact-write repairs, then retest.

## Acceptance gates
1. Run the regression suite; the added CI rejects zero/fewer-than-31 discovered monitor tests.
2. Configure the repository-scoped credential and approved receiver in the host secret manager.
3. Run --once; verify latest run IDs/conclusions against GitHub and receive a signed fresh heartbeat.
4. Test an authorized failure in a disposable workflow; verify failed job trace count, alert and no duplicate for the same run attempt.
5. Exercise 401/403, 429, expired logs, webhook 5xx, restarts and incomplete pagination. Verify pending delivery survives restart and no source credential appears in payloads.
6. Exercise a stopped worker and verify the independent dead-man alert. Only then mark the service live.

The current chat connector still does not expose Actions run/log endpoints. This worker does not add such tools to the chat: making status directly readable here needs a separately authenticated integration. Render is disconnected; connect it through Settings > Connectors before a separately approved service deployment. Hosting charges, secrets, webhook delivery and test-failure generation need separate authorization. No existing hosted build failure has been established from the earlier access error.
