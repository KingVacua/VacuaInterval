# VacuaInterval system state

Shared truth for GitHub, Render and any assistant. If a service disagrees with
this page, this page wins.

- GitHub Actions: every workflow on `ubuntu-24.04`, every workflow in
  `ecosystem/registry.json`.
- One manual probe on a self-hosted runner: `self-hosted-probe.yml`.
- Render free plan runs seven gate commands and writes `vacua/hosted-gate`.
  A commit without the world package reads `5 command(s) passed, 2 skipped`.
- Checks: ecosystem lint (enforce), security audit (HIGH fails), paths, faults,
  state, world, pre-push audit, canon ledger. One check per problem.
- Canon: `book-vacua-canon-verify.yml` re-hashes the six files recorded in
  `bridge/tools/ledger.json` on every push. Locally, `bridge/tools/pre_push_canon.sh`
  runs the same check on the commits a push sends, not on the working tree.
  `hooks/pre-push-chain.sh` runs it after `hooks/pre-push-audit.sh`, so one hook
  covers both gates. An edited recorded file fails until a new revision is locked.
- Rules: `ubuntu-24.04` only, pinned actions, no `pull_request_target`, only
  `book-vacua-approved-repair.yml` writes, self-hosted only for manual-only
  read-only workflows, every workflow in `ecosystem/registry.json`.
- Secrets by name: `GATE_GITHUB_TOKEN`, `GATE_WEBHOOK_SECRET`.
- GitHub-hosted runners start again. The billing block ended before
  2026-12-14 07:03 UTC. Run 49233371784 passed the canon gate on `main`.
- Recording rule: one change, one commit, and that commit updates this page.
  One writer per file. Hashes and text live in the repository, so GitHub, chat
  sessions and parallel runs read the same page.
- Mirror in Notion: "VacuaInterval system state", at
  https://app.notion.com/p/VacuaInterval-system-state-436793225307818497decce966656913
  It holds this same text. If the two disagree, this page wins.

Details: `ops/hosted-gate/RUNBOOK.md`, `ops/hosted-gate/render.yaml`,
`bridge/CANON-BRIDGE.md`.
