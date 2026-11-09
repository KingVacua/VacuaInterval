# BOOK-VACUA MCP snapshot bridge candidate

Read-only Streamable HTTP MCP service, not a deployed or fully synchronized application. Export only Law/Index/BOOK-VACUA from Brain, trusted BOOK-VACUA rules, root WORKING-BIBLE*.md and BOOK-VACUA context Markdown/JSON. Build from the authorized Render checkout; no runtime GitHub token required. Every response identifies the deployed snapshot, not live GitHub HEAD. Auto-deploy refreshes after successful deployments only; no webhook inbox or automatic chat capture is implemented.

From repo root: install requirements.txt; run the bridge unittest suite; run bridge_core.py to create context_snapshot.json; run smoke.py for loopback MCP initialize/list/read testing. Start: python3 -m uvicorn server:app --app-dir projects/BOOK-VACUA/bridge --host 0.0.0.0 --port "$PORT" --no-access-log. Full file paths are beneath projects/BOOK-VACUA/bridge/.

keygen.py writes a new bearer key outside Git with mode 0600 and prints its SHA-256 only. Configure MCP_API_KEY_SHA256 in Render and enter the raw key only in the client secure field. No credential is issued by saving this code. Without a configured hash, private MCP requests fail closed. Health is not end-to-end readiness. Never place a Render API key in this service.

Pinned direct dependencies are not a complete transitive hash lock. Core tests do not verify the installed SDK, public TLS or Perplexity compatibility. Those require CI, smoke and deployed tests. Scope/content/selection limits are enforced; last-chunk delivery is not complete-file receipt. Static-key mode has one principal, no OAuth or publisher. Protect source branches; code can change its own tests.

Hosting/auto-deploy, secret configuration, public endpoint verification, application connector registration and real round-trip testing remain separate approvals/checks. A free-host trial can cold-start and time out. Run-monitor hosting still needs an approved webhook receiver, Actions-read credential and actual durable state. No new database, service or disk is provisioned by this source package.
