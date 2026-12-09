# Merge blocking is off

Status: read-only note. It changes no gate, no registry and no finding.

The coordinated CI tells you when `main` is not fresh. It cannot stop a merge.

## The two checks

- `Review freshness / freshness / freshness evidence`
- `Coordinated evidence gate`

These are the stable names. Do not use `Review freshness / freshness / freshness diagnosis - LANE_PASS` as a required check. The end of that name changes with the result (`LANE_PASS` or `TEST_NOT_PASS:...`), so a required check would never match.

## Branch protection is off

`main` has no branch protection rule and no ruleset. On 2026-12-09 the GitHub API refused to add one and said: "Upgrade to GitHub Pro or make this repository public to enable this feature." The repository is private, and protected branches need a paid plan for private repositories.

## What this means

- A red check shows on the pull request. A person can still merge.
- The gate is evidence, not a block. A merge does not prove that the checks passed.
- To block merges: upgrade the plan or make the repo public, then add a rule for `main` with the two checks above.

## When this changes

When protection is on, replace this file with a short record of the rule. Do not leave a stale claim in either direction.
