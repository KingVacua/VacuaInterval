# BOOK-VACUA MCP snapshot bridge candidate

Read-only Streamable HTTP MCP service, not a deployed or fully synchronized application. Export only Law/Index/BOOK-VACUA from Brain, trusted BOOK-VACUA rules, root WORKING-BIBLE*.md and BOOK-VACUA context Markdown/JSON. Build from the authorized Render checkout; no runtime GitHub token required. Every response identifies the deployed snapshot, not live GitHub HEAD. Auto-deploy refreshes after successful deployments only; no webhook inbox or automatic chat capture is implemented.

From repo root: install requirements.txt; run the bridge unittest suite; run bridge_core.py to create context_snapshot.json; run smoke.py for loopback MCP initialize/list/read testing. Start: python3 -m uvicorn server:app --app-dir projects/BOOK-VACUA/bridge --host 0.0.0.0 --port "$PORT" --no-access-log. Full file paths are beneath projects/BOOK-VACUA/bridge/.

keygen.py writes a new bearer key outside Git with mode 0600 and prints its SHA-256 only. Configure MCP_API_KEY_SHA256 in Render and enter the raw key only in the client secure field. No credential is issued by saving this code. Without a configured hash, private MCP requests fail closed. Health is not end-to-end readiness. Never place a Render API key in this service.

Pinned direct dependencies are not a complete transitive hash lock. Core tests do not verify the installed SDK, public TLS or Perplexity compatibility. Those require CI, smoke and deployed tests. Scope/content/selection limits are enforced; last-chunk delivery is not complete-file receipt. Static-key mode has one principal, no OAuth or publisher. Protect source branches; code can change its own tests.

Hosting/auto-deploy, secret configuration, public endpoint verification, application connector registration and real round-trip testing remain separate approvals/checks. A free-host trial can cold-start and time out. Run-monitor hosting still needs an approved webhook receiver, Actions-read credential and actual durable state. No new database, service or disk is provisioned by this source package.

## Hardening additions (readiness, rotation, limits)

- `GET /readyz` (unauthenticated, no source details) returns 200 only when auth is configured, the snapshot validates, and `RENDER_GIT_COMMIT` (if set) equals the snapshot commit; otherwise 503 with per-check booleans. `/healthz` still reports only that the process is up. Use `/readyz` for deploy verification.
- Key rotation without downtime: set `MCP_API_KEY_SHA256` to two comma-separated digests (new,old), switch clients, then remove the old digest. Malformed, duplicate or more than two entries fail closed (503).
- Rate limits (per process, in memory): `BRIDGE_RATE_LIMIT_PER_MIN` for authenticated requests (default 120) and `BRIDGE_FAILED_AUTH_PER_MIN` for failed attempts (default 30). Over limit returns 429 with `Retry-After`. Failed-attempt throttling never blocks a valid key.
- Audit log: one JSON line per request or denial on the `bridge.audit` logger with method, path, status and an 8-character key fingerprint. No tokens, hashes or source content are logged.
- Receipts: `get_project_manifest` adds `snapshot_sha256` (digest of all source paths and projection hashes) and `source_count`; `get_project_context` adds `remaining_characters` and `total_projection_sha256` so a client can confirm it received and reassembled the whole projection.
- Still true: read-only, no live HEAD check, no OAuth, single principal. Limits reset on restart and are not shared across instances.
