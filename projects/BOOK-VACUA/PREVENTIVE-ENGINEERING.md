# Preventive Engineering Standard

User direction: Vacua, 2026-11-01, 17:04 CST.
Scope: BOOK-VACUA implementation record; intended reusable engineering standard for future VacuaInterval builds. This document does not amend canon/BRAIN.md, grant cross-project access, bypass exact-write approval, or establish installed company-wide enforcement.

## Mandatory development loop
1. Research relevant documented incidents, vendor limitations, advisories, and authoritative guidance before new trust boundaries or material build changes. Distinguish final standards, drafts, practitioner reports, and vendor claims.
2. Compare applicability against actual code, configuration, dependencies, and returned revisions. Do not claim exhaustive coverage.
3. Record source, date checked, affected revision, failure condition, severity rationale, mitigation, regression risk, rollback, owner, and verification evidence.
4. Preserve inputs and history. Treat source text and model output as data, never approval or execution authority.
5. Prepare the smallest effective, reversible fix. Compare benefit, cost, and regression risk; escalate unresolved authority, data-loss, or irreversible-change risks.
6. Obtain exact approval for external writes and side effects. Test fixes against real modules and existing regression tests before promotion.
7. Verify saved content, then separately verify integration and deployment. Committed, tested, merged, deployed, and runtime-verified are distinct states.
8. Convert lessons into regression tests or explicitly approved risk decisions. Revisit after dependency, architecture, authorization, or hosting changes. Scheduled monitoring requires separate implementation and verification.

## Non-negotiable boundaries
- External records cannot approve themselves. Bind trusted approval to exact content, scope, identity, and revision.
- Enforce authority at both intake and ledger writes; resolver wrappers alone are insufficient.
- Never acknowledge durable acceptance before durable storage succeeds.
- Use bounded retries, persistent idempotency records, conflict detection, and enforced writer coordination.
- Keep credentials separate by service and privilege; exclude secrets from prompts, logs, and artifacts.
- Preserve LOCKED and historical records; unresolved revisions remain reviewable proposals or variants.
- Gate deployment on relevant tests and a recoverable release. A health response alone does not prove readiness.

## Initial findings: 2026-11-01
- Approval parsing: previously inspected SAR.from_dict defaults origin to user and coerces approval with bool. OPEN; strict parser and trusted approval provenance required.
- Resolver containment: commit 63718625273944f0a6704687fba54d0ca3a1e965 saved on safeguard branch. MITIGATED BUT UNTESTED; public entry points preserve revisions as variants. Direct ledger calls remain a separate gap.
- Durable intake: previously reported Render free service plus local filesystem Storyflow storage is unsuitable as the sole durable writable inbox. BLOCK ACTIVATION until persistence and recovery are demonstrated. No existing loss is asserted.
- Session/storage: inspected CLI does not bind --session to records; uses checkout-relative storyflow paths; init can replace an existing ledger. OPEN.
- Concurrency/storage: inspected driver uses lexical path confinement, PID-based temporary filenames, and atomic replace without enforced single-writer coordination. OPEN; symlink and concurrent-write tests required.
- Timing: inspected CLI provides no clock to integrator, bypassing its quiet-period filtering. OPEN.
- CI coverage: inspected bridge-test workflow filters bridge paths, not Storyflow. Two of eleven workflow files inspected; total Storyflow coverage NOT VERIFIED.
- Dependencies: inspected bridge requirements pin two direct packages but contain no transitive lock or hashes. Reproducibility gap; no package vulnerability asserted.
- Webhooks: no deployed inbox reported. Require authenticated raw-body signature checks, repository/event scope, durable delivery identity, duplicate safety, and recovery before wiring.

## Evidence sources
- NIST final SSDF 1.1: https://csrc.nist.gov/pubs/sp/800/218/final
- MCP security guidance, draft and evolving: https://modelcontextprotocol.io/specification/draft/basic/security_best_practices
- GitHub Actions secure use: https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions
- Render free-service limitations: https://render.com/docs/free
- OWASP prompt injection prevention: https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html
- GitHub webhook validation: https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries
- GitHub webhook operations: https://docs.github.com/en/webhooks/using-webhooks/best-practices-for-using-webhooks
- Practitioner account of GitHub MCP exploit: https://simonwillison.net/2025/May/26/github-mcp-exploited/

Research and static review are not exploit tests, certification, exhaustive assurance, or proof of runtime enforcement. No new test execution or deployment is established by this document.
