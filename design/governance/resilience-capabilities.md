# Apollyon Resilience Capabilities

Status: proposed design, not implemented runtime features. Companion: read-write-rulebook.md. No claim that other products lack these capabilities is made.

## 1. Blind-Spot Radar
Report what monitoring cannot see. Distinguish HEALTHY, UNHEALTHY, UNKNOWN, and OUT_OF_SCOPE. Record coverage by workflow, trigger, time interval, pagination, and privileges. No findings with incomplete coverage must never become a healthy verdict.

The current observer reads at most 300 recent repository runs, filtered to default-branch pushes created within 24 hours. Scheduled/manual runs, older stuck runs, runner inventory, and independent service health are outside its scope. Scheduled invocations of the existing adaptive workflow are therefore not covered.

Implementation: coverage manifests, targeted scheduled-workflow queries, bounded open-run queries, and durable unresolved-work records. Never expand credentials automatically.
Tests: denied access yields UNKNOWN; pagination exhaustion yields INCOMPLETE; scheduled-run gaps remain visible.

## 2. Recovery Proof Ledger
Distinguish REQUESTED, OBSERVED_EXECUTING, APPLIED, and VERIFIED. Each repair records a hypothesis, exact target, baseline, measurable postconditions, observation window, and operation ID. Recovery without confirmed repair execution is RECOVERED_CAUSE_UNPROVEN.

Implementation: durable provider correlation and independent checks. Exclude unknown and unproven outcomes from repair success metrics.
Tests: accepted dispatch alone is not recovery; successful API response with unhealthy service is not VERIFIED; spontaneous recovery is not credited to remediation.

## 3. Anti-Oscillation Memory
Track actions by stable resource and incident identity. Enforce attempt budgets, cooldowns, conflict rules, and healthy observation windows. Repeated or opposing repairs trip a circuit breaker.

Implementation: durable atomic reservations, deduplication, conflict keys, and authorized resets. Runner-local files and GitHub concurrency alone are insufficient.
Tests: duplicate events do not duplicate writes; failed rollback does not recurse; restart flapping yields HOLD; expired leases cannot authorize delayed writes.

## 4. Shadow Decision Replay
Compare old and candidate policies against sanitized historical fixtures and synthetic failures. Report newly eligible writes, decision divergence, and missing evidence. Replay has no live credentials or external side effects. Historical outcomes do not establish counterfactual safety.

Implementation: versioned deterministic policy fixtures, pinned policy digests, blocked external writes, and reviewed promotion gates.
Tests: broader permissions flag new authority; identical inputs give identical decisions; mutation attempts fail; candidates cannot edit their own promotion criteria.

## 5. Dependency-Aware Incident Bundling
Group related findings using explicit dependencies, runner pools, services, revisions, and time windows. Preserve every child finding and its severity. Correlation alone is not root-cause proof.

Implementation: reviewed dependency graph, reversible grouping, stable incident keys, and separately authorized notifications.
Tests: shared-runner failures form one candidate bundle; unrelated production incidents stay visible; mistaken groups can split; critical children are never suppressed.

## 6. Independent Witness and Continuity Capsule
A separate monitor checks heartbeat age, processing lag, last successful observation, and verification backlog. Use a separate failure domain and alert path. A heartbeat does not prove correct execution or healthy services.

A timestamped continuity capsule records mode, unresolved incidents, operation IDs, policy revision, baseline, coverage limits, and required decisions. It is evidence, not executable instruction or authorization; it does not make this chat continuously active.

Tests: controller shutdown alerts independently; stale capsules are labeled; missing heartbeats cannot trigger unrestricted repair; capsule prompt injection cannot change policy.

## Implementation sequence
1. Fixture tests and coverage manifests.
2. Coverage radar and durable anti-oscillation state.
3. Recovery ledger before repair writes.
4. Independent monitoring before unattended-coverage claims.
5. Replay and incident bundling after evidence formats stabilize.

Every write remains subject to the companion rulebook: scoped authority, exact target, fresh preconditions, stop checks, durable intent, deduplication, verification, and receipts. Activation requires disposable-resource tests, verified protections, credential inventory, retention controls, alert-delivery tests, and required approvals. This document activates nothing.
