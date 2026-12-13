# System state

Shared truth for GitHub, Render and any assistant. If a service disagrees with
this page, this page wins.

- GitHub Actions: 36 workflows, all on `ubuntu-24.04`.
- One manual probe on a self-hosted runner: `self-hosted-probe.yml`.
- Render free plan runs seven gate commands and writes `vacua/hosted-gate`.
  A commit without the world package reads `5 command(s) passed, 2 skipped`.
- Checks: ecosystem lint (enforce), security audit (HIGH fails), paths, faults,
  state, world, pre-push audit. One check per problem.
- Rules: `ubuntu-24.04` only, pinned actions, no `pull_request_target`, only
  `book-vacua-approved-repair.yml` writes, self-hosted only for manual-only
  read-only workflows, every workflow in `ecosystem/registry.json`.
- Secrets by name: `GATE_GITHUB_TOKEN`, `GATE_WEBHOOK_SECRET`.
- Blocked: GitHub-hosted runners do not start (billing). No self-hosted runner
  is registered. Local runs and the Render gate are the only evidence.

Details: `ops/hosted-gate/RUNBOOK.md`, `ops/hosted-gate/render.yaml`.
