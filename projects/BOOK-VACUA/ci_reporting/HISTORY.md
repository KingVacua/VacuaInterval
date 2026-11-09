# Bounded historical failure observations

Automatic history is diagnostic only. The report job receives contents:read plus actions:read; its GH_TOKEN is exposed only to the history step. No write permissions, external persistence, remote artifact code execution, approval or deployment is added. Existing evidence-gate failures remain failures.

The collector lists up to 30 completed runs for the same workflow, event and branch, verifies source repository identity and PR number where applicable, and excludes the current run. It reads at most five usable prior reports per lane. Artifacts must have the expected lane/run/attempt name and valid bounded report identity. Archives are checked for unsafe names, duplicate members, encrypted/nonregular members and size limits. Reports are parsed as data, not imported or executed.

Outputs: ci-summary/history.json and history.md, included with the combined evidence artifact and GitHub step summary. New failures are relative to the nearest available prior report. Recurrence counts and first-seen values are within this bounded window, not lifetime totals. Missing tests are not fixed tests. Missing artifacts, API denial, timeouts and expired history remain explicit gaps; unavailable history never turns current CI green.

Current report schema version 1 does not bind the producer's policy/code digest, so comparisons are observations, not proof of equivalent test meaning or trusted authority. Branch force-pushes and test changes can alter interpretation. Push and PR histories are deliberately separate. Historical payloads are not a security approval source.

Retention remains 14 days. No permanent failure ledger or automatic cross-run storage extension is installed. Collection uses a 90-second between-run budget plus bounded 30-second API calls; the job's timeout is the final cap. Unit tests cover local comparison, archive and scope behavior, not live GitHub API availability.
